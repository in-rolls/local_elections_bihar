"""Row layout, ward labels and checks shared by the municipal ward sources."""

import csv
import hashlib
import json
import unicodedata
from functools import cache

import pyarrow as pa

from local_elections_bihar.paths import ROOT

SEX = {"महिला": "female", "पुरुष": "male", "Female": "female", "Male": "male"}
CATEGORY = {"अनारक्षित": "General", "पिछड़ा वर्ग": "BC", "अनुसूचित जाति": "SC"}
SCHEMA = pa.schema(
    [
        ("election_year", pa.int16()),
        ("city", pa.string()),
        ("office", pa.string()),
        ("ward_id", pa.string()),
        ("ward_id_source", pa.string()),
        ("candidate_name", pa.string()),
        ("relative_name", pa.string()),
        ("sex_recorded", pa.string()),
        ("is_woman", pa.bool_()),
        ("age_reported", pa.int16()),
        ("age_reference", pa.string()),
        ("education_reported", pa.string()),
        ("candidate_category", pa.string()),
        ("votes", pa.int32()),
        ("position", pa.int16()),
        ("is_winner", pa.bool_()),
        ("reservation_category", pa.string()),
        ("is_women_reserved", pa.bool_()),
        ("sex_reservation_conflict", pa.bool_()),
        ("reservation_source_raw", pa.string()),
        ("reservation_basis", pa.string()),
        ("source_kind", pa.string()),
        ("source_file", pa.string()),
        ("source_sha256", pa.string()),
        ("source_row", pa.int32()),
        ("polling_date_reported", pa.string()),
        ("affidavit_url", pa.string()),
        ("raw_record_json", pa.string()),
    ]
)


def source_label(path):
    """Repository-relative path, or the path as given for the sibling's file."""
    return str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path)


@cache
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def ward(value):
    value = str(value).strip().upper()
    return {"73": "22A", "74": "22B", "75": "22C"}.get(value, value)


def reservation(value):
    normalized = unicodedata.normalize("NFC", value)
    category = normalized.split("_")[0].split("(")[0].strip()
    if category not in CATEGORY:
        raise ValueError(f"Unknown reservation category: {value}")
    return CATEGORY[category], "महिला" in normalized


def row(year, ward_raw, name, sex, path, number, raw):
    if sex not in SEX:
        raise ValueError(f"Unrecognized recorded sex: {sex!r}")
    return {
        "election_year": year,
        "city": "Patna",
        "office": "municipal_ward_councilor",
        "ward_id": ward(ward_raw),
        "ward_id_source": str(ward_raw),
        "candidate_name": name.strip(),
        "sex_recorded": sex,
        "is_woman": SEX[sex] == "female",
        "source_file": source_label(path),
        "source_sha256": sha(path),
        "source_row": number,
        "raw_record_json": json.dumps(raw, ensure_ascii=False),
    }


def roster(path):
    """The 2017 ward reservations transcribed from the signed notification."""
    with path.open() as stream:
        rows = list(csv.DictReader(stream))
    result = {r["ward_id"]: r for r in rows}
    if len(rows) != 75 or len(result) != 75:
        raise ValueError("Reservation transcription must have 75 unique wards")
    return result


def validate_winners(rows, year):
    expected = {str(n) for n in range(1, 73)} | {"22A", "22B", "22C"}
    if len(rows) != 75 or {r["ward_id"] for r in rows} != expected:
        raise ValueError(f"Incomplete or duplicated {year} winner frame")


def check_receipts(raw):
    """Stop if a saved file no longer matches the receipt of its download."""
    for line in (raw / "receipts.jsonl").read_text().splitlines():
        r = json.loads(line)
        path = raw / r["file"]
        if r["ok"] and (sha(path) != r["sha256"] or path.stat().st_size != r["bytes"]):
            raise ValueError(f"Source checksum changed: {r['file']}")
