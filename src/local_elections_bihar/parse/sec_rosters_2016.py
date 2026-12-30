"""Read the SEC's 2016 seat-reservation roster PDFs.

The archive page lists, per district, PDFs for zila parishad members, samiti heads,
samiti members, mukhiyas and sarpanches. The PDFs carry text in the legacy
KrutiDev font encoding; only seat numbers (plain digits) and a small fixed
vocabulary of reservation labels are needed, so labels are looked up in a table
of their KrutiDev spellings and anything unrecognized stops the parse.
"""

import argparse
import json
import re
import subprocess
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

# KrutiDev spellings of the roster's reservation labels, with their Unicode text.
# The typists' misspellings that occur are listed; nothing is matched loosely.
CATEGORY = {
    "vukjf{kr": "अनारक्षित",
    "vukfj{kr": "अनारक्षित",
    "vuqlwfpr tkfr": "अनुसूचित जाति",
    "vuqlqfpr tkfr": "अनुसूचित जाति",
    "vuwlwfpr tkfr": "अनुसूचित जाति",
    "vuqlkwfpr tkfr": "अनुसूचित जाति",
    "vuqlwfpr tutkfr": "अनुसूचित जनजाति",
    "vuqlwfpr tu tkfr": "अनुसूचित जनजाति",
    "vuqqlwfpr tutkfr": "अनुसूचित जनजाति",
    "fiNM+k oxZ": "पिछड़ा वर्ग",
    "fiN+M+k oxZ": "पिछड़ा वर्ग",
}
# Share of seat lines that may stay unread (one-off typing slips) before the parse
# is treated as broken; every unread line is reported.
MAX_UNREAD = 0.005
WOMEN = {"efgyk": "महिला", "vU;": "अन्य"}
# Districts typed the seat column differently ("la[;k & 9", "la[;k*&14", "{ks0&9",
# "la[;k 16"); common to all is a serial, a seat name, the seat number, an optional
# 2006 reservation code ("W", "SC W"), then the two reservation columns.
ROW = re.compile(
    r"^\s*(\d+)\s+(.*?\D)(\d+)\s+(?:([A-Za-z]{1,3}(?:\s?[Ww])?)\s+)?"
    r"("
    + "|".join(map(re.escape, CATEGORY))
    + r")\s+("
    + "|".join(map(re.escape, WOMEN))
    # A stray letter from the next column sometimes trails the row.
    + r")(?:\s+\S)?\s*$"
)


def parse(raw, out):
    folder = raw / "reservation_pdfs"
    rows, unread = [], []
    listing = json.loads((folder / "listing.json").read_text())
    if not listing:
        raise ValueError("Empty roster listing; run collect.sec_rosters_2016")
    for item in listing:
        if item["file"] is None:
            continue
        text = subprocess.run(
            ["pdftotext", "-layout", str(folder / item["file"]), "-"],
            capture_output=True,
            check=True,
            text=True,
        ).stdout
        block = None
        for line in text.splitlines():
            if "iz[kaM" in line:
                block = line.split("iz[kaM", 1)[1].split(" ds ")[0].strip(" &-")
            match = ROW.match(line)
            if match:
                rows.append(
                    {
                        "file": item["file"],
                        "district_button": item["district_button"],
                        "office": item["href"].rsplit("/", 1)[-1].removesuffix(".pdf"),
                        "block_krutidev": block,
                        "serial": int(match.group(1)),
                        "seat_no": int(match.group(3)),
                        "reserved_code_2006": match.group(4),
                        "reserved_caste_local": CATEGORY[match.group(5)],
                        "reserved_woman_raw": WOMEN[match.group(6)],
                        "source_line": line,
                    }
                )
            elif (
                re.match(r"^\s*\d+\s+\S", line)
                and "2006" not in line
                and any(word in line for word in (*CATEGORY, *WOMEN))
            ):
                unread.append({"file": item["file"], "line": line})
    pq.write_table(pa.Table.from_pylist(rows), out)
    print(
        json.dumps(
            {
                "rows": len(rows),
                "unread_seat_lines": len(unread),
                "unread": unread,
            },
            ensure_ascii=False,
        )
    )
    if len(unread) > MAX_UNREAD * len(rows):
        raise ValueError("Too many roster lines with a seat number were not read")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("data/raw/audit_sources/2016"))
    parser.add_argument(
        "--out", type=Path, default=Path(".cache/reservation_roster_2016.parquet")
    )
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    parse(args.raw, args.out)


if __name__ == "__main__":
    main()
