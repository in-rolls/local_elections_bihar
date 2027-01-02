"""Write other_sources/gaya_mukhiya_2011/: workbook winners and runners-up."""

import argparse
import collections
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from local_elections_bihar.parse.gaya_2011 import (
    DESCRIPTIONS,
    ROOT,
    SOURCES,
    YEAR_ASSIGNMENT,
    YEAR_RECEIPT,
    link_runner_seats,
    minimum_records,
    pdf_winners,
    runner_names,
    spreadsheet,
    write_csv,
)
from local_elections_bihar.paths import PACKAGE


def metadata(out):
    columns = {}
    for name in [
        "spreadsheet_winner_records",
        "runner_up_records",
    ]:
        table = pq.read_table(out / f"{name}.parquet")
        columns[f"{name}.parquet"] = {
            field.name: {
                "type": str(field.type),
                "nullable": field.nullable,
                "description": DESCRIPTIONS[field.name],
                "null_count": table[field.name].null_count,
                "empty_string_count": sum(
                    value == "" for value in table[field.name].to_pylist()
                ),
                "missing": (
                    "Null for unavailable typed values; empty text preserves "
                    "blank source cell"
                ),
            }
            for field in table.schema
        }
    return columns


def build(root, out):
    winners = pdf_winners(root, "winners")
    excel = spreadsheet(root)
    runners, seat_linkage = link_runner_seats(runner_names(root), winners)
    source_hashes = {
        path: hashlib.sha256((root / path).read_bytes()).hexdigest()
        for path in SOURCES.values()
    }
    for r in runners:
        r.update(
            record_id=f"gaya_runner_{r['source_serial']:03}",
            collection_year=2011,
            election_year=YEAR_ASSIGNMENT["election_year"],
            year_basis=YEAR_ASSIGNMENT["year_basis"],
            district="Gaya",
            office="mukhiya",
            outcome="runner_up",
            source_sha256=source_hashes[r["source_file"]],
            seat_source_sha256=source_hashes[r["seat_source_file"]],
        )
    out.mkdir(parents=True, exist_ok=True)
    issues = []
    excel_rows = []
    for r in excel:
        record = {
            k: v
            if k == "source_row"
            else str(int(v))
            if isinstance(v, float) and v.is_integer()
            else str(v)
            for k, v in r.items()
        }
        record.update(
            election_year=2011,
            source_sha256=source_hashes[r["source_file"]],
            year_basis="Explicit workbook heading",
            district="Gaya",
            office="mukhiya",
            outcome="winner",
            record_id=f"gaya_xls_row_{r['source_row']:03}",
        )
        for field in ["age", "annual_income", "sons", "daughters"]:
            value = record[field + "_raw"]
            record[field] = int(value) if value.isdigit() else None
            if value and record[field] is None:
                issues.append(
                    {
                        "record_id": record["record_id"],
                        "kind": "non_numeric",
                        "field": field,
                        "primary": value,
                        "comparison": "",
                        "source": r["source_file"],
                    }
                )
        if record["age"] is not None and not 18 <= record["age"] <= 120:
            issues.append(
                {
                    "record_id": record["record_id"],
                    "kind": "age_out_of_range",
                    "field": "age",
                    "primary": record["age_raw"],
                    "comparison": "",
                    "source": r["source_file"],
                }
            )
            record["age"] = None
        excel_rows.append(record)
    excel_rows, excluded_excel = minimum_records(excel_rows)
    excel_schema = pa.schema(
        [
            (
                k,
                pa.int64()
                if k
                in {
                    "source_row",
                    "election_year",
                    "age",
                    "annual_income",
                    "sons",
                    "daughters",
                }
                else pa.string(),
            )
            for k in excel_rows[0]
        ]
    )
    pq.write_table(
        pa.Table.from_pylist(excel_rows, schema=excel_schema),
        out / "spreadsheet_winner_records.parquet",
        compression="zstd",
    )
    published_runners, excluded_runners = minimum_records(runners)
    pq.write_table(
        pa.Table.from_pylist(
            published_runners,
            schema=pa.schema(
                [
                    (
                        k,
                        pa.int64()
                        if k
                        in {
                            "source_serial",
                            "source_page",
                            "seat_source_page",
                            "collection_year",
                            "election_year",
                        }
                        else pa.string(),
                    )
                    for k in runners[0]
                ]
            ),
        ),
        out / "runner_up_records.parquet",
        compression="zstd",
    )
    write_csv(
        out / "issues.csv",
        issues,
        ["record_id", "kind", "field", "primary", "comparison", "source"],
    )
    report = {
        "spreadsheet_rows": len(excel),
        "runner_name_rows": len(runners),
        "published_spreadsheet_winners": len(excel_rows),
        "published_runners": len(published_runners),
        "excluded_records": excluded_excel + excluded_runners,
        "runner_seat_linkage": seat_linkage,
        "year_assignment": YEAR_ASSIGNMENT["year_basis"],
        "review_needed": "Extracted PDF/workbook names and outcomes need review",
        "issues_by_kind": dict(collections.Counter(r["kind"] for r in issues)),
        "scope": "Gaya workbook winners and runner-up list; overlapping source claims",
    }
    manifest = {
        "columns": metadata(out),
        "validation": report,
        "year_assignment": {
            "path": "data/manual/PROVENANCE.json",
            "election_year": YEAR_ASSIGNMENT["election_year"],
            "basis": YEAR_ASSIGNMENT["year_basis"],
            "sha256": hashlib.sha256(YEAR_RECEIPT.read_bytes()).hexdigest(),
        },
        "sources": {
            k: {
                "path": "data/raw/2011/reports/" + v,
                "sha256": hashlib.sha256((root / v).read_bytes()).hexdigest(),
            }
            for k, v in SOURCES.items()
        },
        "code_sha256": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in [
                Path(__file__),
                PACKAGE / "parse/gaya_2011.py",
                PACKAGE / "common" / "hindi.py",
                PACKAGE / "common" / "font_map.json",
                PACKAGE / "common" / "kruti_dev_010.json",
                Path("tests/fixtures/2011/gaya_visual_review.csv"),
                Path("uv.lock"),
            ]
        },
        "files": {
            p.name: {
                "bytes": p.stat().st_size,
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            }
            for p in [
                out / name
                for name in (
                    "spreadsheet_winner_records.parquet",
                    "runner_up_records.parquet",
                    "issues.csv",
                )
            ]
        },
    }
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT)
    parser.add_argument(
        "--out", type=Path, default=Path("data/release/other_sources/gaya_mukhiya_2011")
    )
    args = parser.parse_args()
    build(args.raw, args.out)
