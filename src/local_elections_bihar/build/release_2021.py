"""Write data/release/2021/ from saved SEC portal responses, or verify it."""

import argparse
import collections
import hashlib
import json
from pathlib import Path

import polars as pl
import pyarrow.parquet as pq

from local_elections_bihar.build.schema_2021 import OFFICES, TABLES
from local_elections_bihar.common.schema import dictionary_rows, polars_schema
from local_elections_bihar.common.sec_portal import completed_bytes
from local_elections_bihar.parse.sec_portal_2021 import (
    EXCLUDED,
    PHASE,
    Responses,
    build_current,
    build_post,
    mukhiya_frame,
)
from local_elections_bihar.paths import PACKAGE


def validated(name, rows):
    """Rows of one table with the office named, checked against its schema."""
    schema = polars_schema(TABLES[name])
    return TABLES[name].validate(
        pl.DataFrame(
            [
                {c: r.get(c) for c in schema} | {"office": OFFICES[r["post_id"]]}
                for r in rows
            ],
            schema=schema,
            orient="row",
        ),
        lazy=True,
    )


def write_tables(out, tables):
    out.mkdir(parents=True, exist_ok=True)
    # Validate every table before writing any, so a failure leaves no partial release.
    frames = {name: validated(name, tables.pop(name)) for name in TABLES}
    files = []
    for name, model in TABLES.items():
        df = frames[name]
        path = out / f"{name}.parquet"
        temp = path.with_suffix(".tmp")
        df.write_parquet(temp, compression="zstd", statistics=True)
        temp.replace(path)
        files.append(
            {
                "path": path.name,
                "rows": df.height,
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "columns": {
                    r["column"]: {
                        k: v for k, v in r.items() if k not in {"table", "column"}
                    }
                    for r in dictionary_rows(name, TABLES[name])
                },
                "unique_key": list(model.Config.unique),
            }
        )
    return files


def verify(out):
    """Re-read the published files: checksums, row counts, schemas and checks."""
    manifest = json.loads((out / "MANIFEST.json").read_text())
    for info in manifest["files"]:
        path = out / info["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != info["sha256"]:
            raise ValueError(f"Checksum differs from manifest: {path}")
        df = TABLES[path.stem].validate(pl.read_parquet(path), lazy=True)
        if df.height != info["rows"]:
            raise ValueError(f"Row count differs from manifest: {path}")
        if not df["office"].equals(
            df["post_id"].replace_strict(OFFICES, return_dtype=pl.String),
            check_names=False,
        ):
            raise ValueError(f"Office differs from post_id: {path}")
    files = {info["path"] for info in manifest["files"]}
    if files != {f"{name}.parquet" for name in TABLES}:
        raise ValueError("Release files differ from the declared tables")
    for prefix, keys in (
        ("", ["post_id", "unit_id"]),
        ("byelection_", ["phase", "post_id", "unit_id"]),
    ):
        seats = pl.read_parquet(out / f"{prefix}seats.parquet")
        names = ["candidates", "result_rows", "winners"]
        names += ["term_feed_winners"] if not prefix else []
        for name in names:
            rows = pl.read_parquet(out / f"{prefix}{name}.parquet").drop_nulls(
                "unit_id"
            )
            orphans = rows.join(seats, on=keys, how="anti")
            if orphans.height:
                raise ValueError(
                    f"{prefix}{name} rows without a seat: {orphans.height}"
                )
    # Every by-election seat is a seat of the 2021 frame.
    unknown = pl.read_parquet(out / "byelection_seats.parquet").join(
        pl.read_parquet(out / "seats.parquet"), on=["post_id", "unit_id"], how="anti"
    )
    if unknown.height:
        raise ValueError(f"By-election seats outside the 2021 frame: {unknown.height}")
    print(json.dumps({"verified": True, "files": len(files)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--raw", type=Path, default=Path("data/raw/2021/statewide"))
    parser.add_argument(
        "--current-mukhiya",
        type=Path,
        default=Path("data/raw/2021/portal_snapshot_2026"),
    )
    parser.add_argument("--frames", type=Path, default=Path(".cache/2021"))
    parser.add_argument("--out", type=Path, default=Path("data/release/2021"))
    args = parser.parse_args()
    if args.check:
        verify(args.out)
        return

    frames = args.frames
    frame = (
        mukhiya_frame(frames)
        + pq.read_table(frames / "2021/offices/frame.parquet").to_pylist()
    )
    frame = [
        {
            k: u[k]
            for k in (
                "post_id",
                "district_id",
                "block_id",
                "panchayat_id",
                "seat_no",
                "unit_id",
                "district",
                "block",
                "panchayat",
            )
        }
        for u in frame
    ]
    tables = collections.defaultdict(list)
    receipts = {}
    for post in (3, 4, 5, 6, 2, 1):
        directories = (
            ["2021/candidates", "2021/results", "2021/phases"]
            if post == 3
            else [f"2021/offices/p{post}"]
        )
        responses = Responses(args.raw, directories)
        receipts.update(responses.sources)
        units = [u for u in frame if u["post_id"] == post]
        seats, candidates, results, winners = build_post(units, responses)
        for name, rows in [
            ("seats", seats),
            ("candidates", candidates),
            ("result_rows", results),
            ("winners", winners),
        ]:
            tables[name].extend(rows)
        print(
            json.dumps(
                {
                    "post": post,
                    "seats": len(seats),
                    "candidates": len(candidates),
                    "result_rows": len(results),
                    "winners": len(winners),
                }
            ),
            flush=True,
        )
    # By-elections: seats listed per round by the portal's by-election page.
    byelections = Responses(args.raw, ["byelections"])
    receipts.update(byelections.sources)
    bye_frame = pq.read_table(frames / "byelections/frame.parquet").to_pylist()
    for phase in sorted({u["phase"] for u in bye_frame}):
        units = [u for u in bye_frame if u["phase"] == phase]
        built = build_post(units, byelections)
        for name, rows in zip(
            ("seats", "candidates", "result_rows", "winners"), built, strict=True
        ):
            tables[f"byelection_{name}"].extend({**r, "phase": phase} for r in rows)
        print(
            json.dumps(
                {
                    "phase": phase,
                    "seats": len(built[0]),
                    "candidates": len(built[1]),
                    "winners": len(built[3]),
                }
            ),
            flush=True,
        )
    current = Responses(args.raw, ["current/winners", "current/reservations"])
    receipts.update(current.sources)
    legacy = {}
    for kind in ("winners", "reservations"):
        for path in sorted((args.current_mukhiya / kind).glob("*_p3.jsonl.gz")):
            event = completed_bytes(path.read_bytes())
            if event is None:
                raise ValueError(f"Incomplete mukhiya current-feed ledger: {path}")
            stem = path.name.removesuffix(".jsonl.gz").removesuffix("_p3")
            legacy[f"current/{kind}/p3/{stem}"] = event
    built = build_current(current, legacy, frame)
    tables["term_feed_winners"] = built["winners"]
    tables["term_feed_reservations"] = built["reservations"]
    files = write_tables(args.out, tables)
    manifest = {
        "year": 2021,
        "phase": PHASE,
        "offices": sorted({u["post_id"] for u in frame}),
        "excluded_source_fields": EXCLUDED,
        "files": files,
        "source_directory_digests": receipts,
        "source_digest_method": (
            "SHA-256 of sorted relative ledger paths + NUL + each file SHA-256 digest"
        ),
        "code_sha256": {
            name: hashlib.sha256((PACKAGE / name).read_bytes()).hexdigest()
            for name in [
                "build/release_2021.py",
                "parse/sec_portal_2021.py",
                "build/schema_2021.py",
                "common/matching.py",
                "common/sec_portal.py",
                "common/schema.py",
            ]
        },
    }
    (args.out / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    print(json.dumps({f["path"]: f["rows"] for f in files}))
    verify(args.out)


if __name__ == "__main__":
    main()
