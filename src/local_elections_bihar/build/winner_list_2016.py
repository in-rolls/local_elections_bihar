"""Write other_sources/sec_winner_list_2016/; compare it with the 2016 release."""

import argparse
import csv
import hashlib
import json
from pathlib import Path

import polars as pl

from local_elections_bihar.build.schema_2016 import WinnerListRecord
from local_elections_bihar.collect.sec_results_2016 import Ledger, html_of
from local_elections_bihar.collect.sec_winner_list_2016 import (
    URL,
    VERSION,
    current_page,
)
from local_elections_bihar.common.schema import dictionary_rows, polars_schema
from local_elections_bihar.parse.sec_results_2016 import GENDER, age, text
from local_elections_bihar.parse.sec_winner_list_2016 import (
    COMPARISON,
    COVERAGE,
    KEY,
    REVIEW,
    assign,
    compare,
    parse_view,
    review,
)
from local_elections_bihar.paths import PACKAGE


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(raw, seats_path, out):
    seats = pl.read_parquet(seats_path).filter(pl.col("office") == "mukhiya")
    records, coverage = [], []
    for path in sorted((raw / "2016/winner_list").glob("*.jsonl.gz")):
        events = Ledger(path).completed(VERSION)
        if events is None:
            raise ValueError(f"Unfinished winner-list ledger: {path}")
        views = [(i, e) for i, e in enumerate(events) if e["step"] == "view"]
        if [e["page"] for _, e in views] != list(range(1, len(views) + 1)):
            raise ValueError(f"Non-consecutive winner-list pages in {path.name}")
        district, block = views[0][1]["district"], views[0][1]["block"]
        messages, block_rows = set(), []
        for index, event in views:
            html = html_of(event)
            if current_page(html) != event["page"]:
                raise ValueError(f"Saved page differs from requested: {path.name}")
            sha = hashlib.sha256(html.encode()).hexdigest()
            message, rows = parse_view(html, f"{path.name}#{index}")
            messages.add(message)
            for number, cells in enumerate(rows, 1):
                (sr, panchayat, seat, reservation, name, father) = cells[:6]
                gender, years, category, education, mobile, address = cells[6:12]
                if gender not in GENDER:
                    raise ValueError(f"Unknown gender {gender!r} in {path.name}")
                block_rows.append(
                    {
                        "district_code": district,
                        "block_code": block,
                        "sr_no": int(sr),
                        "panchayat_name": panchayat,
                        "seat_label": seat,
                        "reserved_raw": text(reservation),
                        "winner_name": text(name),
                        "father_husband_name": text(father),
                        "candidate_woman_raw": gender,
                        "candidate_woman": GENDER[gender],
                        "age": age(years, path.name),
                        "age_raw": text(years),
                        "candidate_caste_raw": text(category),
                        "education": text(education),
                        "mobile_number": text(mobile),
                        "address": text(address),
                        "source_file": path.name,
                        "source_event": index,
                        "page": event["page"],
                        "source_row": number,
                        "fetched_at": event["fetched_at"],
                        "page_sha256": sha,
                    }
                )
        if len(messages) != 1:
            raise ValueError(f"Pages disagree on no-record in {path.name}")
        message = messages.pop()
        block_seats = seats.filter(
            pl.col("district_code") == district, pl.col("block_code") == block
        )
        assign(block_rows, block_seats, path.name)
        listed = {(district, block, r["unit_code"]) for r in block_rows}
        units = [r["unit_code"] for r in block_rows]
        for r in block_rows:
            r["unit_repeated"] = units.count(r["unit_code"]) > 1
        records.extend(block_rows)
        no_record = {
            k
            for k, s in zip(
                block_seats.select(KEY).iter_rows(),
                block_seats["status"],
                strict=True,
            )
            if s == "no_record"
        }
        no_winner = set(
            block_seats.filter(pl.col("winner_note").is_not_null())
            .select(KEY)
            .iter_rows()
        )
        coverage.append(
            {
                "district_code": district,
                "block_code": block,
                "block": block_seats["block"][0],
                "frame_seats": block_seats.height,
                "ovc_no_record_seats": len(no_record),
                "ovc_no_winner_seats": len(no_winner),
                "message": message or None,
                "pages": len(views),
                "listed": len(block_rows),
                "listed_no_record_seats": len(listed & no_record),
                "listed_no_winner_seats": len(listed & no_winner),
                "source_file": path.name,
            }
        )
    if not coverage:
        raise ValueError("No winner-list ledgers found")
    schema = polars_schema(WinnerListRecord)
    df = pl.DataFrame(
        [{c: r[c] for c in schema} for r in records], schema=schema, orient="row"
    )
    df = WinnerListRecord.validate(df, lazy=True)
    out.mkdir(parents=True, exist_ok=True)
    table = out / "winner_list_records.parquet"
    df.write_parquet(table, compression="zstd", statistics=True)
    published = seats_path.parent
    candidates = pl.read_parquet(published / "candidates.parquet").filter(
        pl.col("office") == "mukhiya"
    )
    winners = pl.read_parquet(published / "winners.parquet").filter(
        pl.col("office") == "mukhiya"
    )
    tables = {
        "coverage.csv": (COVERAGE, coverage),
        "comparison.csv": (COMPARISON, compare(df, winners)),
        "no_winner_review.csv": (REVIEW, review(df, seats, candidates)),
    }
    for name, (columns, rows) in tables.items():
        with (out / name).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    ledgers = sorted((raw / "2016/winner_list").glob("*.jsonl.gz"))
    manifest = {
        "year": 2016,
        "source": URL,
        "files": [
            {
                "path": table.name,
                "rows": df.height,
                "sha256": digest(table),
                "columns": {
                    r["column"]: {
                        k: v for k, v in r.items() if k not in {"table", "column"}
                    }
                    for r in dictionary_rows(table.name, WinnerListRecord)
                },
            },
            *(
                {"path": name, "rows": len(rows), "sha256": digest(out / name)}
                for name, (_, rows) in tables.items()
            ),
        ],
        "inputs_sha256": {
            name: digest(published / name)
            for name in ("seats.parquet", "candidates.parquet", "winners.parquet")
        },
        "source_ledgers": {p.name: digest(p) for p in ledgers},
        "code_sha256": {
            name: digest(PACKAGE / name)
            for name in (
                "build/winner_list_2016.py",
                "parse/sec_winner_list_2016.py",
                "collect/sec_winner_list_2016.py",
                "collect/sec_results_2016.py",
                "build/schema_2016.py",
            )
        },
    }
    (out / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    print(json.dumps({"records": df.height, "blocks": len(coverage)}))


def verify(out, seats_path):
    manifest = json.loads((out / "MANIFEST.json").read_text())
    for info in manifest["files"]:
        if digest(out / info["path"]) != info["sha256"]:
            raise ValueError(f"Checksum differs from manifest: {out / info['path']}")
    df = pl.read_parquet(out / "winner_list_records.parquet")
    if df.schema != pl.Schema(polars_schema(WinnerListRecord)):
        raise ValueError(f"Winner-list dtypes differ from the schema: {df.schema}")
    df = WinnerListRecord.validate(df, lazy=True)
    repeated = df.select(KEY).is_duplicated()
    if not repeated.equals(df["unit_repeated"], check_names=False):
        raise ValueError("Repeated seats differ from unit_repeated")
    seats = pl.read_parquet(seats_path).filter(pl.col("office") == "mukhiya")
    orphans = df.join(seats.select(KEY).unique(), on=KEY, how="anti")
    if orphans.height:
        raise ValueError(f"Winner-list rows outside the 2016 frame: {orphans.height}")
    print(json.dumps({"verified": True, "records": df.height}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("data/raw/2016/statewide"))
    parser.add_argument(
        "--seats", type=Path, default=Path("data/release/2016/seats.parquet")
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("data/release/other_sources/sec_winner_list_2016"),
    )
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if not args.check:
        build(args.raw, args.seats, args.out)
    verify(args.out, args.seats)


if __name__ == "__main__":
    main()
