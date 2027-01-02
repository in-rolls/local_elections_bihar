"""Collect the SEC's 2017 municipal ward winners (Patna only so far)."""

import argparse
from pathlib import Path

from bs4 import BeautifulSoup

from local_elections_bihar.collect.sec_results_2016 import form_state
from local_elections_bihar.common.collector import Collector
from local_elections_bihar.paths import RAW as RAW_ROOT

RAW = RAW_ROOT / "sec_ulb_winners_2017" / "patna"
OLD = "https://sec.bihar.gov.in/old-sec/UWCL.aspx"


def collect(raw):
    collector = Collector(raw)
    body = collector.fetch("winners_2017_form.html", OLD)
    hidden, _, chosen = form_state(body)
    body = collector.fetch(
        "winners_2017_district.html",
        OLD,
        data={**hidden, **chosen, "ddlDistrict": "28", "__EVENTTARGET": "ddlDistrict"},
    )
    hidden, options, chosen = form_state(body)
    if ("280401301", "Patna Nagar Nigam") not in options["ddlPanchayat"]:
        raise ValueError("Patna corporation absent from 2017 form")
    body = collector.fetch(
        "winners_2017_page1.html",
        OLD,
        data={
            **hidden,
            **chosen,
            "ddlPanchayat": "280401301",
            "btnSubmit": "View",
            "__EVENTTARGET": "",
            "__EVENTARGUMENT": "",
        },
    )
    for number in range(2, 5):
        hidden, _, chosen = form_state(body)
        body = collector.fetch(
            f"winners_2017_page{number}.html",
            OLD,
            data={
                **hidden,
                **chosen,
                "__EVENTTARGET": "gvWard",
                "__EVENTARGUMENT": f"Page${number}",
            },
        )
        selected = BeautifulSoup(body, "html.parser").select("#gvWard tr td table span")
        if len(selected) != 1 or selected[0].get_text(strip=True) != str(number):
            raise ValueError(f"Winner pager did not reach page {number}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, default=RAW)
    collect(parser.parse_args().raw)


if __name__ == "__main__":
    main()
