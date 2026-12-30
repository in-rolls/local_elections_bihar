"""Download confirmed 2021 winners' affidavits and locate education pages."""

import argparse
import concurrent.futures
import csv
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import requests
from PIL import Image
from tenacity import Retrying, retry_if_exception_type, stop_after_delay

from local_elections_bihar.common.sec_portal import (
    TransientError,
    retry_after,
    retry_wait,
)

LOCAL = threading.local()
KEY = ["district_id", "block_id", "panchayat_id", "candidate_serial"]
ROOT = Path("data/raw/2021/affidavits")
CACHE_ROOT = Path("data/build/2021/affidavits")
AFFIDAVITS = Path("data/release/other_sources/affidavits_2021")
MIN_FREE_BYTES = 5 * 1024**3


def frame(source, out):
    records = pq.read_table(source).to_pylist()
    if not records or any(r["year"] != 2021 or r["post_id"] != 3 for r in records):
        raise ValueError("Expected explicitly dated 2021 mukhiya records")
    candidates = {}
    for row in records:
        if row["kind"] != "candidates":
            continue
        key = tuple(row[k] for k in KEY)
        if key in candidates:
            raise ValueError("Duplicate candidate key")
        candidates[key] = row
    winners = []
    for row in records:
        if row["kind"] != "results" or row["elected"] is not True:
            continue
        key = tuple(row[k] for k in KEY)
        candidate = candidates[key]
        name = re.sub(r"\s*\(विजेता\)\s*$", "", row["candidate_name"]).strip()
        document_id = "_".join(str(v) for v in key)
        winners.append(
            {
                **{k: row[k] for k in KEY},
                "document_id": document_id,
                "year": 2021,
                "post_id": 3,
                "candidate_name": candidate["candidate_name"],
                "result_name": row["candidate_name"],
                "name_matches": name == candidate["candidate_name"].strip(),
                "candidate_woman_raw": candidate["candidate_woman_raw"],
                "candidate_age": candidate["candidate_age"],
                "affidavit_url": candidate["affidavit_url"],
                "candidate_source_url": candidate["source_url"],
                "result_source_url": row["source_url"],
            }
        )
    if len({tuple(w[k] for k in KEY[:-1]) for w in winners}) != len(winners):
        raise ValueError("Multiple winners for a seat")
    if not winners:
        raise ValueError("No confirmed winners")
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(winners), out, compression="zstd")
    print(
        json.dumps(
            {
                "winners": len(winners),
                "name_review": sum(not w["name_matches"] for w in winners),
            }
        )
    )


def download(row):
    folder = ROOT / row["document_id"]
    folder.mkdir(parents=True, exist_ok=True)
    target, meta = folder / "source.pdf", folder / "download.json"
    if target.exists() and meta.exists():
        try:
            saved = json.loads(meta.read_text())
        except json.JSONDecodeError:
            saved = {}
        if (
            saved.get("url") == row["affidavit_url"]
            and saved.get("sha256") == hashlib.sha256(target.read_bytes()).hexdigest()
        ):
            return saved
    if shutil.disk_usage(folder).free < MIN_FREE_BYTES:
        raise OSError("Disk reserve reached; download paused")
    if not hasattr(LOCAL, "session"):
        LOCAL.session = requests.Session()
        LOCAL.session.headers["User-Agent"] = "local-elections-bihar research archive"

    def attempt():
        start = time.monotonic()
        event = {
            "url": row["affidavit_url"],
            "fetched_at": datetime.now(UTC).isoformat(),
            "ok": False,
        }
        try:
            r = LOCAL.session.get(row["affidavit_url"], timeout=(30, 180))
            event["status"] = r.status_code
            event["final_url"] = getattr(r, "url", row["affidavit_url"])
            if r.status_code == 429 or r.status_code >= 500:
                raise TransientError(
                    str(r.status_code), retry_after(r.headers.get("Retry-After"))
                )
            if r.status_code >= 400:
                (folder / "http_error_response.bin").write_bytes(r.content)
            r.raise_for_status()
            if not r.content.startswith(b"%PDF"):
                (folder / "unexpected_response.bin").write_bytes(r.content)
                raise ValueError("Affidavit response is not a PDF")
            event.update(
                sha256=hashlib.sha256(r.content).hexdigest(),
                bytes=len(r.content),
            )
            part = target.with_suffix(".part")
            if shutil.disk_usage(folder).free - len(r.content) < MIN_FREE_BYTES:
                raise OSError("Disk reserve reached; download paused")
            part.write_bytes(r.content)
            length = getattr(r, "headers", {}).get("Content-Length")
            encoding = getattr(r, "headers", {}).get("Content-Encoding")
            if length and not encoding and int(length) != len(r.content):
                raise ValueError("PDF length differs from Content-Length")
            event["pages"] = pdf_pages(part)
            if target.exists() and file_hash(target) != event["sha256"]:
                for pattern in ["page_*.txt", "page_*.png", "pages.json"]:
                    for cached in (CACHE_ROOT / row["document_id"]).glob(pattern):
                        cached.unlink()
            part.replace(target)
            event["ok"] = True
            temporary_meta = meta.with_suffix(".tmp")
            temporary_meta.write_text(json.dumps(event, indent=2) + "\n")
            temporary_meta.replace(meta)
            return event
        except (
            requests.RequestException,
            ValueError,
            TransientError,
            subprocess.SubprocessError,
            OSError,
        ) as error:
            event["reason"] = str(error)
            raise
        finally:
            event["seconds"] = time.monotonic() - start
            with gzip.open(folder / "requests.jsonl.gz", "at", encoding="utf-8") as log:
                log.write(json.dumps(event) + "\n")

    return Retrying(
        retry=retry_if_exception_type(
            (requests.ConnectionError, requests.Timeout, TransientError)
        ),
        stop=stop_after_delay(7200),
        wait=retry_wait,
        reraise=True,
    )(attempt)


def page_score(text):
    lower = text.lower()
    return (
        4 * bool(re.search(r"educ\w*|qualific\w*|शैक्ष|शैक्षणिक", lower))
        + 2 * bool(re.search(r"bio\s*[- ]?\s*data|candidate", lower))
        + bool(re.search(r"profession|elected|married", lower))
    )


def pdf_pages(path):
    result = subprocess.run(
        ["pdfinfo", str(path)], capture_output=True, text=True, check=True, timeout=30
    )
    match = re.search(r"^Pages:\s+(\d+)", result.stdout, re.MULTILINE)
    if match is None or int(match[1]) < 1:
        raise ValueError("PDF has no readable page count")
    return int(match[1])


def render_page(source, page, prefix, dpi=110):
    subprocess.run(
        [
            "pdftoppm",
            "-f",
            str(page),
            "-l",
            str(page),
            "-r",
            str(dpi),
            "-gray",
            "-png",
            "-singlefile",
            str(source),
            str(prefix),
        ],
        capture_output=True,
        check=True,
        timeout=60,
    )
    return prefix.with_suffix(".png")


def locate(row):
    source = ROOT / row["document_id"] / "source.pdf"
    folder = CACHE_ROOT / row["document_id"]
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "pages.json"
    if output.exists() and all(
        "rotation_checked" in x for x in json.loads(output.read_text())
    ):
        return json.loads(output.read_text())
    count = pdf_pages(source)
    info = subprocess.run(
        ["pdfinfo", "-f", "1", "-l", str(count), str(source)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    sizes = {
        int(n): (float(w), float(h))
        for n, w, h in re.findall(r"Page\s+(\d+) size:\s+([\d.]+) x ([\d.]+)", info)
    }
    embedded = subprocess.run(
        ["pdftotext", "-layout", str(source), "-"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\f")
    found = []
    for page in range(1, pdf_pages(source) + 1):
        target = folder / f"page_{page:02d}.txt"
        if not target.exists():
            image = render_page(source, page, folder / "ocr_page")
            result = subprocess.run(
                ["tesseract", str(image), "stdout", "-l", "eng+hin", "--psm", "11"],
                capture_output=True,
                check=True,
                env={**os.environ, "OMP_THREAD_LIMIT": "1"},
                timeout=90,
            )
            target.write_text(result.stdout.decode())
            image.unlink()
        score = page_score(target.read_text())
        embedded_score = page_score(embedded[page - 1]) if page <= len(embedded) else 0
        rotation = 0
        if score < 4 and sizes.get(page, (0, 1))[0] > sizes.get(page, (0, 1))[1]:
            image = render_page(source, page, folder / "orientation_page")
            with Image.open(image) as original:
                for angle in [-90, 90]:
                    rotated = folder / "rotated.png"
                    original.rotate(angle, expand=True).save(rotated)
                    result = subprocess.run(
                        [
                            "tesseract",
                            str(rotated),
                            "stdout",
                            "-l",
                            "eng+hin",
                            "--psm",
                            "11",
                        ],
                        capture_output=True,
                        check=True,
                        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
                        timeout=90,
                    )
                    text = result.stdout.decode()
                    (folder / f"page_{page:02d}_rotation_{angle}.txt").write_text(text)
                    if page_score(text) > score:
                        score, rotation = page_score(text), angle
                    rotated.unlink()
            image.unlink()
        found.append(
            {
                "page": page,
                "score": score,
                "embedded_score": embedded_score,
                "rotation": rotation,
                "rotation_checked": True,
            }
        )
    selected = [x for x in found if max(x["score"], x["embedded_score"]) >= 4]
    for item in selected:
        image = render_page(
            source,
            item["page"],
            folder / f"page_{item['page']:02d}",
            dpi=140,
        )
        if item["rotation"]:
            with Image.open(image) as original:
                original.rotate(item["rotation"], expand=True).save(image)
    output.write_text(json.dumps(found, indent=2) + "\n")
    return {
        "document_id": row["document_id"],
        "pages": len(found),
        "matches": [x for x in found if x["score"] >= 4],
    }


BINARY = [
    "graduate_plus",
    "illiterate",
    "prior_elected",
    "reserved_woman_from_affidavit",
]


def read_reviews(path, ids):
    with path.open() as source:
        rows = list(csv.DictReader(source))
    if len({r["document_id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate review document")
    if {r["document_id"] for r in rows} != set(ids):
        raise ValueError("Review must cover every frame document exactly once")
    for row in rows:
        row["page"] = int(row["page"])
        for field in BINARY:
            if row[field] not in {"", "0", "1"}:
                raise ValueError(f"Invalid binary value: {field}")
            row[field] = int(row[field]) if row[field] else None
        if row["review_status"] not in {
            "visually_checked",
            "needs_review",
            "source_missing",
        }:
            raise ValueError("Invalid review status")
        if row["page_kind"] not in {
            "candidate_biography",
            "candidate_affidavit",
            "fee_receipt",
            "proposer_biography",
        }:
            raise ValueError("Invalid page kind")
        if row["page_kind"] in {"fee_receipt", "proposer_biography"} and any(
            row[f] is not None for f in BINARY[:3]
        ):
            raise ValueError("Non-candidate page cannot supply elite attributes")
        if (
            row["education_level"]
            in {
                "ambiguous",
                "missing_document",
                "not_stated",
                "school_only",
                "unspecified_educated",
            }
            and row["graduate_plus"] is not None
        ):
            raise ValueError("Unresolved qualification must not assign degree status")
        row["additional_pages"] = [
            int(p) for p in row["additional_pages"].split(";") if p
        ]
    return {r["document_id"]: r for r in rows}


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(frame_path, review_path, out):
    frame_rows = pq.read_table(frame_path).to_pylist()
    ids = [r["document_id"] for r in frame_rows]
    if len(set(ids)) != len(ids) or not ids:
        raise ValueError("Empty or duplicate affidavit frame")
    reviews = read_reviews(review_path, ids)
    rows, documents, artifacts = [], {}, {}
    pages_out = out.parent / "education_pages"
    pages_out.mkdir(parents=True, exist_ok=True)
    for row in frame_rows:
        doc = row["document_id"]
        folder = ROOT / doc
        meta = json.loads((folder / "download.json").read_text())
        if meta["url"] != row["affidavit_url"] or meta["sha256"] != file_hash(
            folder / "source.pdf"
        ):
            raise ValueError(f"Source mismatch: {doc}")
        review = reviews[doc]
        page = review["page"]
        for selected in [page, *review["additional_pages"]]:
            if not 1 <= selected <= meta["pages"]:
                raise ValueError(f"Review page outside document: {doc}")
            target = pages_out / f"{doc}_p{selected:02d}.png"
            shutil.copyfile(CACHE_ROOT / doc / f"page_{selected:02d}.png", target)
            artifacts[str(target.relative_to(out.parent))] = file_hash(target)
        scores = json.loads((CACHE_ROOT / doc / "pages.json").read_text())
        selected = [
            s["page"]
            for s in scores
            if max(s["score"], s.get("embedded_score", 0)) >= 4
        ]
        rows.append(
            {
                **row,
                **review,
                "review_method": "Codex visual transcription; no second reviewer",
                "document_sha256": meta["sha256"],
                "document_fetched_at": meta["fetched_at"],
                "source_page_url": f"{row['affidavit_url']}#page={page}",
                "page_artifact": f"education_pages/{doc}_p{page:02d}.png",
                "locator_selected_review_page": page in selected,
            }
        )
        documents[doc] = meta
    table = pa.Table.from_pylist(rows)
    for field in BINARY:
        table = table.set_column(
            table.schema.get_field_index(field),
            field,
            pa.array([r[field] for r in rows], type=pa.int8()),
        )
    pq.write_table(table, out, compression="zstd")
    with out.with_suffix(".csv").open("w") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=table.column_names, lineterminator="\n"
        )
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    **row,
                    "additional_pages": ";".join(map(str, row["additional_pages"])),
                }
            )
    coverage = []
    for quota in [0, 1, None]:
        group = [r for r in rows if r["reserved_woman_from_affidavit"] == quota]
        coverage.append(
            {
                "reserved_woman_from_affidavit": quota,
                "winners": len(group),
                "degree_classified": sum(r["graduate_plus"] is not None for r in group),
            }
        )
    manifest = {
        "frame_sha256": file_hash(frame_path),
        "review_sha256": file_hash(review_path),
        "output_sha256": file_hash(out),
        "csv_sha256": file_hash(out.with_suffix(".csv")),
        "rows": len(rows),
        "degree_classified": sum(r["graduate_plus"] is not None for r in rows),
        "reserved_woman_from_affidavit_classified": sum(
            r["reserved_woman_from_affidavit"] is not None for r in rows
        ),
        "coverage_by_document_reservation": coverage,
        "review_method": (
            "Codex inspected candidate biographies and affidavits; "
            "no independent second coding. Coverage is not an accuracy estimate."
        ),
        "locator": (
            "Tesseract eng+hin, psm 11, 110 dpi; embedded text and "
            "landscape rotation fallback; qualifications are visually transcribed, "
            "not OCR parsed."
        ),
        "schema": {f.name: str(f.type) for f in table.schema},
        "documents": documents,
        "page_artifact_sha256": artifacts,
    }
    out.with_suffix(".json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )
    print(
        json.dumps(
            {
                k: manifest[k]
                for k in [
                    "rows",
                    "degree_classified",
                    "reserved_woman_from_affidavit_classified",
                    "coverage_by_document_reservation",
                ]
            }
        )
    )


def download_status(rows, out):
    """Snapshot every requested document, including pending and failed work."""
    records = []
    for row in rows:
        folder = ROOT / row["document_id"]
        meta, failure = folder / "download.json", folder / "failure.json"
        try:
            saved = json.loads(meta.read_text()) if meta.exists() else {}
        except json.JSONDecodeError:
            saved = {}
        pdf = folder / "source.pdf"
        valid = (
            saved.get("ok") is True
            and saved.get("url") == row["affidavit_url"]
            and pdf.exists()
            and pdf.stat().st_size == saved.get("bytes")
        )
        try:
            error = json.loads(failure.read_text()) if failure.exists() else {}
        except json.JSONDecodeError:
            error = {"reason": "Incomplete failure metadata; retry"}
        if meta.exists() and not saved:
            error = {"reason": "Incomplete download metadata; retry"}
        records.append(
            {
                **{k: row[k] for k in KEY},
                "document_id": row["document_id"],
                "affidavit_url": row["affidavit_url"],
                "download_status": "downloaded"
                if valid
                else ("failed" if error else "pending"),
                "reason": None if valid else error.get("reason"),
                "source_sha256": saved.get("sha256") if valid else None,
                "bytes": saved.get("bytes") if valid else None,
                "pages": saved.get("pages") if valid else None,
                "fetched_at": saved.get("fetched_at") if valid else None,
            }
        )
    schema = pa.schema(
        [(k, pa.int64()) for k in KEY]
        + [
            (k, pa.string())
            for k in [
                "document_id",
                "affidavit_url",
                "download_status",
                "reason",
                "source_sha256",
                "fetched_at",
            ]
        ]
        + [(k, pa.int64()) for k in ["bytes", "pages"]]
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    temporary = out.with_suffix(".tmp")
    pq.write_table(
        pa.Table.from_pylist(records, schema=schema), temporary, compression="zstd"
    )
    temporary.replace(out)
    summary = {
        "at": datetime.now(UTC).isoformat(),
        "documents": len(records),
        **{
            status: sum(r["download_status"] == status for r in records)
            for status in ["downloaded", "failed", "pending"]
        },
        "bytes": sum(r["bytes"] or 0 for r in records),
        "validation": "PDF signature/pages/SHA256 at download; size at snapshot",
    }
    out.with_suffix(".json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary), flush=True)
    return summary


def download_all(rows, workers, out):
    """Bound outstanding work; a source failure cannot discard other records."""
    if workers < 1:
        raise ValueError("workers must be positive")
    districts = defaultdict(deque)
    for row in rows:
        districts[row["district_id"]].append(row)
    interleaved = []
    while any(districts.values()):
        for queue in districts.values():
            if queue:
                interleaved.append(queue.popleft())
    iterator = iter(interleaved)
    completed_count = 0
    last_snapshot = time.monotonic()
    download_status(rows, out)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        pending = {}

        def submit():
            row = next(iterator, None)
            if row is not None:
                pending[pool.submit(download, row)] = row

        for _ in range(workers):
            submit()
        try:
            while pending:
                done, _ = concurrent.futures.wait(
                    pending, timeout=60, return_when=concurrent.futures.FIRST_COMPLETED
                )
                if time.monotonic() - last_snapshot >= 60:
                    download_status(rows, out)
                    last_snapshot = time.monotonic()
                for future in done:
                    row = pending.pop(future)
                    failure = ROOT / row["document_id"] / "failure.json"
                    try:
                        future.result()
                        failure.unlink(missing_ok=True)
                    except (
                        requests.RequestException,
                        ValueError,
                        TransientError,
                        subprocess.SubprocessError,
                    ) as error:
                        record = {
                            "document_id": row["document_id"],
                            "at": datetime.now(UTC).isoformat(),
                            "reason": str(error),
                            "type": type(error).__name__,
                        }
                        failure.parent.mkdir(parents=True, exist_ok=True)
                        failure.write_text(json.dumps(record) + "\n")
                        print(json.dumps(record), flush=True)
                    completed_count += 1
                    if completed_count % 50 == 0:
                        download_status(rows, out)
                        last_snapshot = time.monotonic()
                    submit()
        finally:
            download_status(rows, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "stage", choices=["frame", "download", "locate", "export", "status"]
    )
    parser.add_argument(
        "--frame", type=Path, default=AFFIDAVITS / "affidavit_frame.parquet"
    )
    parser.add_argument(
        "--source", type=Path, default=AFFIDAVITS / "mukhiya_2021.parquet"
    )
    parser.add_argument(
        "--review", type=Path, default=AFFIDAVITS / "education_review.csv"
    )
    parser.add_argument("--out", type=Path, default=AFFIDAVITS / "education.parquet")
    parser.add_argument(
        "--status-out",
        type=Path,
        default=Path("data/build/2021/download_status.parquet"),
    )
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.stage == "frame":
        frame(args.source, args.frame)
        return
    if args.stage == "export":
        export(args.frame, args.review, args.out)
        return
    rows = pq.read_table(args.frame).to_pylist()
    if args.limit:
        rows = rows[: args.limit]
    if args.stage == "status":
        download_status(rows, args.status_out)
        return
    if args.stage == "download":
        download_all(rows, args.workers, args.status_out)
        return
    operation = locate
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
        for result in pool.map(operation, rows):
            print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
