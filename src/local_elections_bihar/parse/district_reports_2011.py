"""Parse the collected 2011 district Mukhiya winner reports with source receipts."""

import collections
import hashlib
import re

from local_elections_bihar.parse.gaya_2011 import (
    DESCRIPTIONS,
    FIELDS,
    YEAR_ASSIGNMENT,
    pdf_winners,
)

CATEGORY_LABELS = {
    "unreserved": {"अनारक्षित", "सामान्य", "अना0", "सा0"},
    "SC": {"अनुसूचितजाति", "अनुसुचितजाति", "अनु0जाति", "अनु0जाती", "आरक्षितअनु0जाति"},
    "ST": {"अनुसूचितजनजाति", "अनुसुचितजनजाति", "अनु0जनजाति"},
    "BC": {"पिछडावर्ग", "पिछड़ावर्ग", "पि0वर्ग", "पि0व0", "आरक्षितपि0वर्ग"},
    "EBC": {
        "अतिपिछडावर्ग",
        "अतिपिछड़ावर्ग",
        "अत्यन्तपिछडावर्ग",
        "अत्यंतपिछडावर्ग",
        "अत्यंतपिछड़ावर्ग",
    },
}
# 1 / 0 / null (NAMING.md); "अन्य" keeps its text in candidate_woman_raw
GENDERS = {"महिला": 1, "महीला": 1, "पुरुष": 0, "पुरूष": 0, "अन्य": None}
NUMBERS = ("age", "annual_income", "sons", "daughters")
INTS = {
    "collection_year",
    "election_year",
    "source_serial",
    "source_page",
    "decode_issue_count",
    *NUMBERS,
}
INT8 = {"reserved_woman", "candidate_woman"}
BOOLS = {
    "missing_block",
    "seat_label_repeated",
    "name_within_block_repeated",
}
DESCRIPTIONS = {
    **DESCRIPTIONS,
    "district_raw": "District folder label; source file/page retained for verification",
    "block": "Hindi crosswalk available for Gaya only; otherwise null",
    "election_year": (
        "2011, based on maintainer confirmation and prior-election headings"
    ),
    "candidate_woman": (
        "1 woman, 0 man, from explicit source labels (null for other); "
        "no name inference"
    ),
    "seat_label_repeated": (
        "Repeated literal block/panchayat label within district; "
        "null if either label is missing"
    ),
    "name_within_block_repeated": (
        "Repeated literal name within district/block; null if name or block missing"
    ),
    "duplicate_of_record_id": (
        "First record with identical decoded source cells and block in this PDF; "
        "null for first occurrence or any decoding failure"
    ),
    "reserved_caste": (
        "Exact reviewed source-label mapping to unreserved/SC/ST/BC/EBC; "
        "ambiguous labels null"
    ),
    "reserved_woman": (
        "1 for an explicit female label; 0 for explicit other/male; otherwise null"
    ),
    "decode_issue_count": (
        "Cells set to null because glyph ordering could not be resolved; see issues.csv"
    ),
    "missing_block": (
        "No readable block label recovered from heading; no carry-forward "
        "or address-based inference"
    ),
    "year_basis": ("Year evidence; see data/manual/PROVENANCE.json"),
}


def reservation(value):
    """Map explicit text only; keep BC and EBC distinct as the source writes them."""
    text = re.sub(r"[\s,./()\-]", "", (value or "").replace("\u0966", "0"))
    female = any(word in text for word in ("महिला", "महीला"))
    other = any(word in text for word in ("अन्य", "पुरुष", "पुरूष"))
    women = None if female == other else int(female)
    for suffix in ("महिला", "महीला", "अन्य", "पुरुष", "पुरूष"):
        text = text.removesuffix(suffix)
    category = next(
        (key for key, values in CATEGORY_LABELS.items() if text in values), None
    )
    return category, women


def release_records(records):
    """Keep located, named winners once; retain source-row evidence for exclusions."""
    kept, exclusions = [], []
    duplicates = 0
    for row in records:
        missing = [
            key
            for key in ["district_raw", "block_raw", "panchayat_raw", "candidate_name"]
            if not (row[key] or "").strip()
        ]
        if missing:
            exclusions.append(
                {
                    "source_file": row["source_file"],
                    "source_serial": row["source_serial"],
                    "source_page": row["source_page"],
                    "field": ",".join(missing),
                    "kind": "excluded_missing_location_or_name",
                    "detail": (
                        "Required source label missing; "
                        "no verified replacement supplied"
                    ),
                    "source_box": row["source_box"],
                }
            )
        elif row["duplicate_of_record_id"] is not None:
            duplicates += 1
        else:
            kept.append(dict(row))
    seats = collections.Counter(
        (r["district_raw"], r["block_raw"], r["panchayat_raw"]) for r in kept
    )
    names = collections.Counter(
        (r["district_raw"], r["block_raw"], r["candidate_name"]) for r in kept
    )
    for row in kept:
        row["seat_label_repeated"] = (
            seats[(row["district_raw"], row["block_raw"], row["panchayat_raw"])] > 1
        )
        row["name_within_block_repeated"] = (
            names[(row["district_raw"], row["block_raw"], row["candidate_name"])] > 1
        )
    return kept, exclusions, duplicates


def winner_table(raw):
    """Read every district report: records, issues, coverage and source hashes."""
    files = sorted(raw.glob("winners/*/*GPM.pdf"))
    if not files:
        raise ValueError(f"No Mukhiya reports under {raw}")
    records, issues, coverage = [], [], []
    sources = {}
    for file in files:
        relative = str(file.relative_to(raw))
        digest = hashlib.sha256(file.read_bytes()).hexdigest()
        sources[relative] = digest
        decode_issues = []
        rows = pdf_winners(raw, "winners", relative, decode_issues)
        for issue in decode_issues:
            issues.append(
                {
                    "source_file": relative,
                    "source_serial": issue["source_serial"],
                    "source_page": issue["source_page"],
                    "field": FIELDS[issue["column"]],
                    "kind": "unresolved_glyph_order",
                    "detail": issue["reason"],
                    "source_box": issue["source_box"],
                }
            )
        issue_counts = collections.Counter(x["source_serial"] for x in decode_issues)
        seats = collections.Counter(
            (r["block_raw"], r["panchayat_raw"])
            for r in rows
            if r["block_raw"] and r["panchayat_raw"]
        )
        names = collections.Counter(
            (r["block_raw"], r["candidate_name"])
            for r in rows
            if r["block_raw"] and r["candidate_name"]
        )
        first_record = {}
        for row in rows:
            serial = row.pop("serial")
            row.update(
                record_id=f"{file.parent.name}_mukhiya_{serial:04}",
                collection_year=2011,
                election_year=YEAR_ASSIGNMENT["election_year"],
                year_basis=YEAR_ASSIGNMENT["year_basis"],
                district_raw=file.parent.name,
                office="mukhiya",
                outcome="winner",
                source_serial=serial,
                source_sha256=digest,
                decode_issue_count=issue_counts[serial],
                missing_block=not row["block_raw"],
                seat_label_repeated=(
                    seats[(row["block_raw"], row["panchayat_raw"])] > 1
                    if row["block_raw"] and row["panchayat_raw"]
                    else None
                ),
                name_within_block_repeated=(
                    names[(row["block_raw"], row["candidate_name"])] > 1
                    if row["block_raw"] and row["candidate_name"]
                    else None
                ),
                candidate_woman=GENDERS.get(row["candidate_woman_raw"]),
            )
            row["reserved_caste"], row["reserved_woman"] = reservation(
                row["reserved_raw"]
            )
            content_key = (row["block_raw"], *(row[field] for field in FIELDS[1:]))
            row["duplicate_of_record_id"] = None
            if not row["decode_issue_count"]:
                row["duplicate_of_record_id"] = first_record.get(content_key)
                first_record.setdefault(content_key, row["record_id"])
            for field in NUMBERS:
                value = row[field + "_raw"]
                row[field] = int(value) if value and value.isdecimal() else None
                if (
                    field == "age"
                    and row[field] is not None
                    and not 18 <= row[field] <= 120
                ):
                    row[field] = None
                if value and row[field] is None:
                    issues.append(
                        {
                            "source_file": relative,
                            "source_serial": serial,
                            "source_page": row["source_page"],
                            "field": field,
                            "kind": "invalid_numeric",
                            "detail": value,
                            "source_box": row["source_box"],
                        }
                    )
            records.append(row)
        coverage.append(
            {
                "district_raw": file.parent.name,
                "source_file": relative,
                "pages": max(r["source_page"] for r in rows),
                "winner_records": len(rows),
                "reserved_labels_present": sum(bool(r["reserved_raw"]) for r in rows),
                "reserved_caste_mapped": sum(
                    r["reserved_caste"] is not None for r in rows
                ),
                "reserved_woman_mapped": sum(
                    r["reserved_woman"] is not None for r in rows
                ),
                "missing_block_records": sum(r["missing_block"] for r in rows),
                "rows_with_repeated_seat_labels": sum(
                    bool(r["seat_label_repeated"]) for r in rows
                ),
                "decode_issue_cells": len(decode_issues),
                "duplicate_content_records": sum(
                    r["duplicate_of_record_id"] is not None for r in rows
                ),
            }
        )
        print(file.parent.name, len(rows), flush=True)
    source_record_count = len(records)
    records, exclusions, duplicate_count = release_records(records)
    issues.extend(exclusions)
    return {
        "records": records,
        "issues": issues,
        "coverage": coverage,
        "sources": sources,
        "source_records": source_record_count,
        "excluded": len(exclusions),
        "exact_repeats": duplicate_count,
    }
