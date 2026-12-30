"""Collect the SEC's 2022 municipal ward winners (Patna only so far)."""

import argparse
import json
from pathlib import Path

from local_elections_bihar.common.collector import Collector
from local_elections_bihar.paths import RAW as RAW_ROOT

RAW = RAW_ROOT / "sec_ulb_winners_2022" / "patna"
BASE = "http://sec2021.bihar.gov.in/SEC_NP_P2_01/"
WINNERS = BASE + "Admin/WinningCandidatesPost_Wise.aspx"
PARAMS = {"district_id": 28, "subdivision_id": -1, "post_id": 3, "npid": 310}


def collect(raw):
    collector = Collector(raw)
    collector.fetch("winners_2022_form.html", WINNERS)
    collector.fetch("controls_2022.js", BASE + "assets/js/ControlNP1.min.js")
    body = collector.fetch(
        "winners_2022.json", WINNERS + "/GetWinningCandidtes", payload=PARAMS
    )
    records = json.loads(json.loads(body)["d"])
    if len(records) != 75 or {r["wardno"] for r in records} != set(range(1, 76)):
        raise ValueError("Incomplete 2022 Patna winner frame")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    collect(parser.parse_args().raw)


if __name__ == "__main__":
    main()
