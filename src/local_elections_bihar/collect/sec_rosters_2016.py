"""Download the SEC's 2016 seat-reservation roster PDFs, listed per district."""

import argparse
import hashlib
import json
from pathlib import Path

import requests
from bs4 import BeautifulSoup

from local_elections_bihar.collect.sec_results_2016 import AGENT

DISTRICTS = 38
PAGE = "https://sec.bihar.gov.in/old-sec/Reservation.aspx"
BASE = "https://sec.bihar.gov.in/old-sec/"


def download(raw):
    session = requests.Session()
    session.headers["User-Agent"] = AGENT
    soup = BeautifulSoup(session.get(PAGE, timeout=120).text, "html.parser")
    hidden = {
        i["name"]: i.get("value", "") for i in soup.select("input[type=hidden][name]")
    }
    buttons = [(i["name"], i["value"]) for i in soup.select("input[type=submit][name]")]
    if len(buttons) != DISTRICTS:
        raise ValueError(f"Expected {DISTRICTS} district buttons, found {len(buttons)}")
    folder = raw / "reservation_pdfs"
    folder.mkdir(parents=True, exist_ok=True)
    listing = []
    for name, label in buttons:
        page = BeautifulSoup(
            session.post(PAGE, data={**hidden, name: label}, timeout=120).text,
            "html.parser",
        )
        for link in page.select("a[href$='.pdf']"):
            href = link["href"]
            path = folder / href.replace("/", "__")
            status = 200
            if not path.exists():
                response = session.get(BASE + href, timeout=300)
                status = response.status_code
                if status == 200:
                    if not response.content.startswith(b"%PDF"):
                        raise ValueError(f"Not a PDF: {href}")
                    path.write_bytes(response.content)
            # Some linked PDFs no longer exist on the server; record, do not guess.
            listing.append(
                {
                    "district_button": label,
                    "href": href,
                    "status": status,
                    "file": path.name if path.exists() else None,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()
                    if path.exists()
                    else None,
                }
            )
    if not listing:
        raise ValueError("The archive page listed no roster PDFs")
    (folder / "listing.json").write_text(
        json.dumps(listing, indent=1, ensure_ascii=False)
    )
    missing = [x["href"] for x in listing if x["file"] is None]
    print(
        json.dumps(
            {"districts": len(buttons), "pdfs": len(listing), "missing": missing}
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=Path("data/raw/audit_sources/2016"))
    download(parser.parse_args().raw)


if __name__ == "__main__":
    main()
