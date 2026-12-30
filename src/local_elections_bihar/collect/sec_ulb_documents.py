"""Collect the SEC's municipal reservation notices and election letters."""

import argparse
from pathlib import Path

from local_elections_bihar.common.collector import Collector
from local_elections_bihar.paths import RAW as RAW_ROOT

RAW = RAW_ROOT / "sec_ulb_documents"


def collect(raw):
    collector = Collector(raw)
    for name, url in {
        "archive.html": "https://sec.bihar.gov.in/SECOfficial/archiveNP.aspx",
        "reservation_2017.html": "https://sec.bihar.gov.in/old-sec/ULBReservation.aspx",
        "reservation_2017.pdf": (
            "https://sec.bihar.gov.in/old-sec/Reservation/ULBReservation/Patna.pdf"
        ),
        "reservation_process_2022.pdf": (
            "https://sec.bihar.gov.in/Documents/Instruction_Letters/Reservation%20Process.pdf"
        ),
        "election_schedule_2017.pdf": (
            "https://sec.bihar.gov.in/old-sec/letters/Letter%201557.pdf"
        ),
    }.items():
        body = collector.fetch(name, url)
        if name.endswith(".pdf") and not body.startswith(b"%PDF"):
            raise ValueError(f"Invalid PDF: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    collect(parser.parse_args().raw)


if __name__ == "__main__":
    main()
