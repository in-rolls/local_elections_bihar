"""Write data/release/2011/ from the district Mukhiya winner reports."""

import argparse
import collections
import hashlib
import json
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from local_elections_bihar.parse.district_reports_2011 import (
    BOOLS,
    DESCRIPTIONS,
    INT8,
    INTS,
    reservation,
    winner_table,
)
from local_elections_bihar.parse.gaya_2011 import (
    ROOT,
    YEAR_ASSIGNMENT,
    YEAR_RECEIPT,
    write_csv,
)
from local_elections_bihar.paths import PACKAGE


def build(raw, out):
    read = winner_table(raw)
    records, issues = read["records"], read["issues"]
    coverage, sources = read["coverage"], read["sources"]
    schema = pa.schema(
        [
            (
                name,
                pa.int8()
                if name in INT8
                else pa.int64()
                if name in INTS
                else pa.bool_()
                if name in BOOLS
                else pa.string(),
            )
            for name in records[0]
        ]
    )
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(
        pa.Table.from_pylist(records, schema=schema),
        out / "winners.parquet",
        compression="zstd",
    )
    write_csv(out / "coverage.csv", coverage, list(coverage[0]))
    write_csv(
        out / "issues.csv",
        issues,
        [
            "source_file",
            "source_serial",
            "source_page",
            "field",
            "kind",
            "detail",
            "source_box",
        ],
    )
    labels = collections.Counter(r["reserved_raw"] for r in records)
    label_rows = [
        {
            "reserved_raw": label,
            "records": count,
            "reserved_caste": reservation(label)[0],
            "reserved_woman": reservation(label)[1],
        }
        for label, count in sorted(
            labels.items(), key=lambda item: (-item[1], item[0] or "")
        )
    ]
    write_csv(out / "reservation_labels.csv", label_rows, list(label_rows[0]))
    validation = {
        "source_records": read["source_records"],
        "excluded_missing_location_or_name": read["excluded"],
        "excluded_exact_repeats": read["exact_repeats"],
        "districts": len(sources),
        "pages": sum(r["pages"] for r in coverage),
        "winner_records": len(records),
        "election_year": YEAR_ASSIGNMENT["election_year"],
        "year_basis": YEAR_ASSIGNMENT["year_basis"],
        "source_serials": "Consecutive from 1 within each PDF; checked before output",
        "record_ids_unique": len({r["record_id"] for r in records}) == len(records),
        "missing_block_records": sum(r["missing_block"] for r in records),
        "decode_issue_cells": sum(r["decode_issue_count"] for r in records),
        "duplicate_content_records": sum(
            r["duplicate_of_record_id"] is not None for r in records
        ),
        "reserved_labels_present": sum(bool(r["reserved_raw"]) for r in records),
        "reserved_caste_mapped": sum(r["reserved_caste"] is not None for r in records),
        "reserved_woman_mapped": sum(r["reserved_woman"] is not None for r in records),
        "rows_with_repeated_seat_labels": sum(
            bool(r["seat_label_repeated"]) for r in records
        ),
        "scope": (
            "Source winner records, not all candidates, unique seats or "
            "statewide completeness"
        ),
        "overlap": (
            "Includes the same 338 primary Gaya PDF records as the pilot; do "
            "not add the two counts"
        ),
    }
    metadata = {
        "validation": validation,
        "year_assignment": {
            "path": "data/manual/PROVENANCE.json",
            "election_year": YEAR_ASSIGNMENT["election_year"],
            "basis": YEAR_ASSIGNMENT["year_basis"],
            "sha256": hashlib.sha256(YEAR_RECEIPT.read_bytes()).hexdigest(),
        },
        "sources": sources,
        "source_root": "data/raw/2011/reports",
        "code_sha256": {
            name: hashlib.sha256((PACKAGE / name).read_bytes()).hexdigest()
            for name in [
                "build/release_2011.py",
                "parse/district_reports_2011.py",
                "parse/gaya_2011.py",
                "common/hindi.py",
                "common/font_map.json",
            ]
        },
        "columns": {
            f.name: {
                "type": str(f.type),
                "nullable": f.nullable,
                "description": DESCRIPTIONS[f.name],
            }
            for f in schema
        },
        "files": {
            p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(out.iterdir())
            if p.is_file() and p.name not in {"MANIFEST.json", "README.md"}
        },
    }
    (out / "MANIFEST.json").write_text(json.dumps(metadata, indent=2) + "\n")
    print(json.dumps(validation))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=ROOT)
    parser.add_argument("--out", type=Path, default=Path("data/release/2011"))
    args = parser.parse_args()
    build(args.raw, args.out)
