"""Write the municipal ward tables: release/2017/, release/2022/ and their link.

    python -m local_elections_bihar.build.release_municipal

One builder covers both years because the ward link and the conflict report
compare them. Only Patna has been collected.
"""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from local_elections_bihar.collect import (
    sec_ulb_documents,
)
from local_elections_bihar.collect import sec_ulb_winners_2017 as collect_2017
from local_elections_bihar.collect import sec_ulb_winners_2022 as collect_2022
from local_elections_bihar.common.municipal import SCHEMA, check_receipts, sha
from local_elections_bihar.parse import (
    sec_ulb_winners_2017,
    sec_ulb_winners_2022,
    tcpd_ulb,
)
from local_elections_bihar.paths import CHECKS, DATA, PACKAGE, RELEASE

ROSTER = DATA / "manual" / "sec_ulb_reservations_2017" / "patna.csv"
TCPD = Path("../local_elections/data/reference/tcpd/tcpd_casi_ulb_v1.1.csv")
OUT_CHECKS = CHECKS / "municipal_2017_2022"
LINK = "municipal_corporation_ward_2017_2022.parquet"
COLUMNS = PACKAGE / "build" / "municipal_columns.csv"
CODE = [
    "build/release_municipal.py",
    "build/municipal_columns.csv",
    "common/municipal.py",
    "parse/sec_ulb_winners_2017.py",
    "parse/sec_ulb_winners_2022.py",
    "parse/tcpd_ulb.py",
]


def check_roster(path, notification):
    receipt = json.loads(path.with_name(f"{path.stem}_receipt.json").read_text())
    if sha(path) != receipt["sha256"]:
        raise ValueError("Reservation transcription checksum changed")
    if sha(notification) != receipt["source_sha256"]:
        raise ValueError("Reservation transcription source changed")


def write_year(out, tables, year):
    out.mkdir(parents=True, exist_ok=True)
    with COLUMNS.open() as stream:
        columns = {
            r["column"]: {"type": r["type"], "description": r["description"]}
            for r in csv.DictReader(stream)
        }
    files = []
    for name, records in tables.items():
        path = out / f"{name}.parquet"
        table = pa.Table.from_pylist(records, schema=SCHEMA)
        pq.write_table(table, path, compression="zstd")
        files.append(
            {
                "path": path.name,
                "rows": table.num_rows,
                "sha256": sha(path),
                "columns": columns,
            }
        )
    manifest = {
        "year": year,
        "coverage": "Patna Municipal Corporation ward councilors",
        "files": files,
        "code_sha256": {name: sha(PACKAGE / name) for name in CODE},
    }
    (out / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )


def build(
    release=RELEASE,
    checks_out=OUT_CHECKS,
    *,
    raw_2017=collect_2017.RAW,
    raw_2022=collect_2022.RAW,
    documents=sec_ulb_documents.RAW,
    roster=ROSTER,
    tcpd=TCPD,
):
    sha.cache_clear()
    for raw in (raw_2017, raw_2022, documents):
        check_receipts(raw)
    check_roster(roster, documents / "reservation_2017.pdf")
    first, conflicts = sec_ulb_winners_2017.rows(raw_2017, roster)
    second = sec_ulb_winners_2022.rows(raw_2022)
    candidates = tcpd_ulb.rows(tcpd, roster)
    for r in first + second + candidates:
        r["sex_reservation_conflict"] = r["is_women_reserved"] and not r["is_woman"]
    by_ward = {r["ward_id"]: r for r in first}
    secondary = {r["ward_id"]: r for r in candidates if r["is_winner"]}
    checks = []
    for ward_id, primary in by_ward.items():
        other = secondary[ward_id]
        for field in ["candidate_name", "is_woman", "age_reported"]:
            if primary[field] != other[field]:
                checks.append(
                    {
                        "ward_id": ward_id,
                        "field": field,
                        "official_value": primary[field],
                        "tcpd_value": other[field],
                    }
                )
    transitions = [
        {
            "ward_id": r["ward_id"],
            "year_from": 2017,
            "year_to": 2022,
            "women_reserved_from": by_ward[r["ward_id"]]["is_women_reserved"],
            "women_reserved_to": r["is_women_reserved"],
            "category_from": by_ward[r["ward_id"]]["reservation_category"],
            "category_to": r["reservation_category"],
            "ward_label_link_basis": "2017_22abc_labels_and_2022_ui_aliases_73_74_75",
            "boundary_equivalence_verified": False,
            "post_quota_open_transition": by_ward[r["ward_id"]]["is_women_reserved"]
            and not r["is_women_reserved"],
        }
        for r in second
    ]
    write_year(
        release / "2017",
        {"winners": first, "candidates": candidates},
        2017,
    )
    write_year(release / "2022", {"winners": second}, 2022)
    links = release / "linkage"
    links.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(transitions), links / LINK)
    checks_out.mkdir(parents=True, exist_ok=True)
    (checks_out / "source_conflicts.json").write_text(
        json.dumps(
            {
                "reservation_conflicts": conflicts,
                "tcpd_winner_differences": checks,
                "age_2022": (
                    "API age is retrieval-year dependent; not age at the 2022 election."
                ),
                "tcpd_polling_date": (
                    "21-05-2017 on all rows; not adopted as a verified Patna date."
                ),
                "sex_reservation_conflicts": [
                    {k: r[k] for k in ["election_year", "ward_id", "sex_recorded"]}
                    for r in first + second
                    if r["sex_reservation_conflict"]
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n"
    )
    profile = {
        str(year): {
            "winners": len(rows),
            "women_winners": sum(r["is_woman"] for r in rows),
            "women_reserved": sum(r["is_women_reserved"] for r in rows),
            "women_in_non_women_reserved": sum(
                r["is_woman"] and not r["is_women_reserved"] for r in rows
            ),
            "education_missing": sum(r.get("education_reported") is None for r in rows),
        }
        for year, rows in [(2017, first), (2022, second)]
    }
    profile.update(
        tcpd_candidates=len(candidates),
        reservation_conflicts=len(conflicts),
        tcpd_winner_differences=len(checks),
        post_quota_open_transitions=sum(
            r["post_quota_open_transition"] for r in transitions
        ),
        reservation_transitions=dict(
            Counter(
                f"{int(r['women_reserved_from'])}->{int(r['women_reserved_to'])}"
                for r in transitions
            )
        ),
    )
    (checks_out / "profile.json").write_text(json.dumps(profile, indent=2) + "\n")
    print(json.dumps(profile, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tcpd", type=Path, default=TCPD)
    build(tcpd=parser.parse_args().tcpd)


if __name__ == "__main__":
    main()
