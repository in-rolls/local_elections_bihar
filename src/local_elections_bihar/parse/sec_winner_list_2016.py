"""Parse the 2016 Mukhiya winner list (old-sec/wcl.aspx) saved by collect_winner_list.

Writes one row per listed winner, keyed by the seat frame's district, block and
panchayat (unit) codes, and one coverage row per collected block. Each page
element that carries data is mapped explicitly; an unknown header, message or
seat outside the 2016 frame stops the build. `--check` re-verifies the outputs.
"""

import re
import unicodedata

import polars as pl
from bs4 import BeautifulSoup

from local_elections_bihar.collect.sec_winner_list_2016 import (
    GRID,
)
from local_elections_bihar.parse.sec_results_2016 import NO_RECORD

HEADER = (
    "SR No.",
    "Panchayat Name",
    "नि० क्षे० सं०",
    "Reservation Status",
    "Candidate Name",
    "Father/Husband Name",
    "Gender",
    "Age",
    "Category",
    "Educational Qualification",
    "Mobile No.",
    "Address",
    "Candidate Photo",
    "Affidavit",
)
KEY = ["district_code", "block_code", "unit_code"]
COVERAGE = (
    "district_code",
    "block_code",
    "block",
    "frame_seats",
    "ovc_no_record_seats",
    "ovc_no_winner_seats",
    "message",
    "pages",
    "listed",
    "listed_no_record_seats",
    "listed_no_winner_seats",
    "source_file",
)


NAMESAKE = re.compile(r"\s*\(\d+\)\s*$")


def fold(value):
    """Case, punctuation and spacing removed; a trailing namesake mark "(1)" too.

    Only punctuation and separators go, by Unicode category: a regex \\W would
    also drop Devanagari vowel signs (रामचन्द्र -> रमचनदर).
    """
    text = NAMESAKE.sub("", unicodedata.normalize("NFC", value or "")).casefold()
    return "".join(c for c in text if unicodedata.category(c)[0] not in "PZ")


def parse_view(html, where):
    soup = BeautifulSoup(html, "html.parser")
    message = soup.select_one("#lblMsg")
    message = message.get_text(" ", strip=True) if message else ""
    if message not in ("", NO_RECORD):
        raise ValueError(f"Unexpected message in {where}: {message!r}")
    grid = soup.select_one(f"#{GRID}")
    rows = []
    if grid is not None:
        trs = grid.select("tr")
        header = tuple(c.get_text(" ", strip=True) for c in trs[0].select("th,td"))
        if header != HEADER:
            raise ValueError(f"Unexpected winner-list header in {where}: {header}")
        for tr in trs[1:]:
            cells = [
                td.get_text(" ", strip=True)
                for td in tr.find_all("td", recursive=False)
            ]
            if len(cells) == len(HEADER):
                rows.append(cells)
            # The pager row, and the rows of the table nested inside it.
            elif not (tr.select("a[href*='Page$']") or tr.find_parent("td")):
                raise ValueError(f"Unexpected winner-list row in {where}: {cells}")
    if bool(rows) == (message == NO_RECORD):
        raise ValueError(f"Page has both or neither rows and no-record: {where}")
    return message, rows


def label_key(label):
    """Seat label compared without case, spacing or zero padding of its number.

    The two forms print the same seat as Shankarpur/MAURAKABIYAHI/01 and /1, or
    Sahebganj/Madhopur  Hajari/5 with one space or two.
    """
    parts = [" ".join(p.split()).casefold() for p in (label or "").split("/")]
    if parts and parts[-1].isdigit():
        parts[-1] = str(int(parts[-1]))
    return tuple(parts)


def assign(rows, block_seats, where):
    """Set each winner-list row's frame unit_code, in place, and how it was found.

    The number at the end of the list's seat label is a territorial number, not
    the frame's dropdown code (Bisfi/Bhairva/17 is frame unit 19), so codes are
    never matched. A row is first matched to the seat whose ovc.aspx page printed
    the same label (see label_key); no-record pages print one too, but some
    print none or drop the number (Jhajha/CHAI/). The rest are matched by
    panchayat name to the one unclaimed frame seat of that name in the block.
    Anything else stops the build.
    """
    by_label, by_name = {}, {}
    for unit, label, seat_label in block_seats.select(
        "unit_code", "unit", "seat_label"
    ).iter_rows():
        if seat_label is not None:
            by_label.setdefault(label_key(seat_label), set()).add(unit)
        by_name.setdefault(fold(label.split(" - ", 1)[-1]), set()).add(unit)
    claimed = set()
    for r in rows:
        units = by_label.get(label_key(r["seat_label"]), set())
        if len(units) == 1:
            r["unit_code"], r["match_basis"] = next(iter(units)), "seat_label"
            claimed.add(r["unit_code"])
    for r in rows:
        if "unit_code" in r:
            continue
        units = by_name.get(fold(r["panchayat_name"]), set()) - claimed
        if len(units) != 1:
            raise ValueError(
                f"Winner-list row {r['seat_label']!r} in {where} matches "
                f"{sorted(units) or 'no'} frame seats"
            )
        r["unit_code"], r["match_basis"] = units.pop(), "panchayat_name"
    labels = dict(block_seats.select("unit_code", "unit").iter_rows())
    for r in rows:
        r["label_matches_frame"] = fold(r["panchayat_name"]) == fold(
            labels[r["unit_code"]].split(" - ", 1)[-1]
        )


COMPARISON = (
    "district_code",
    "block_code",
    "unit_code",
    "ovc_sr_no",
    "ovc_winner",
    "wcl_sr_no",
    "wcl_winner",
    "agree_verbatim",
    "agree_folded",
)


def compare(records, winners):
    """Winner-list name against the ovc.aspx-derived winner, seat by seat.

    Covers every listed seat that also has a winner in winners.parquet; a seat
    listed twice gives two rows.
    """
    joined = records.join(winners, on=KEY, how="inner").sort([*KEY, "sr_no"])
    return [
        {
            "district_code": r["district_code"],
            "block_code": r["block_code"],
            "unit_code": r["unit_code"],
            "ovc_sr_no": r["sr_no_right"],
            "ovc_winner": r["candidate_name"],
            "wcl_sr_no": r["sr_no"],
            "wcl_winner": r["winner_name"],
            "agree_verbatim": r["winner_name"] == r["candidate_name"],
            "agree_folded": fold(r["winner_name"]) == fold(r["candidate_name"]),
        }
        for r in joined.iter_rows(named=True)
    ]


REVIEW = (
    "district_code",
    "block_code",
    "unit_code",
    "block",
    "unit",
    "winner_note",
    "candidate_rows",
    "leader_sr_no",
    "leader_name",
    "leader_floor",
    "rival_sr_no",
    "rival_ceiling",
    "leader_variants",
    "wcl_rows",
    "wcl_names",
    "decision",
    "proposed_sr_no",
    "proposed_winner",
    "reason",
    "review_status",
)


def review(records, seats, candidates):
    """Evidence and a rule-based decision for each seat whose rows name no winner.

    Rows are grouped into candidates by serial. A candidate's floor is the lowest
    recorded count and its ceiling the sum of recorded counts, the reading in which
    repeated rows are partial counts. The leader has the highest floor; it wins
    under either reading if that floor exceeds every rival's ceiling. The winner
    list (wcl.aspx) reads the same records and repeats their duplicates.
    Decisions are proposals for review.
    """
    out = []
    for seat in seats.filter(pl.col("winner_note").is_not_null()).sort(KEY).to_dicts():
        where = [pl.col(k) == seat[k] for k in KEY]
        rows = candidates.filter(*where).to_dicts()
        groups = {}
        for r in rows:
            ident = r["sr_no"] if r["sr_no"] is not None else r["candidate_name"]
            groups.setdefault(ident, []).append(r)
        bounds = []
        for ident, members in groups.items():
            votes = [m["votes"] for m in members if m["votes"] is not None]
            if votes:
                bounds.append((min(votes), sum(votes), ident, members))
        bounds.sort(key=lambda b: (-b[0], str(b[2])))
        floor, _, leader, members = bounds[0]
        rival = max(bounds[1:], key=lambda b: b[1], default=None)
        robust = rival is None or floor > rival[1]
        variants = sorted(
            {(m["candidate_name"], m["father_husband_name"]) for m in members}
        )
        names = records.filter(*where)["winner_name"].to_list()
        leader_names = {fold(m["candidate_name"]) for m in members}
        if seat["winner_note"] == "tied_top_vote":
            decision = "undecided"
            reason = f"top vote counts tied at {floor}, with no recorded lot winner"
        elif not robust:
            decision = "undecided"
            reason = (
                f"leader floor {floor} does not exceed rival ceiling {rival[1]}; "
                "the result depends on how the repeated rows are read"
            )
        elif not names:
            decision = "votes_only"
            reason = f"floor {floor} exceeds every rival ceiling; no winner-list row"
        elif any(fold(n) not in leader_names for n in names):
            decision = "conflict"
            reason = "the winner list names someone other than the vote leader"
        elif len(variants) > 1:
            decision = "supported_if_same_person"
            reason = (
                f"floor {floor} exceeds every rival ceiling and the winner list "
                "agrees, provided the leader's rows, which share a serial but "
                "differ in name or father/husband name, are one person"
            )
        else:
            decision = "supported"
            reason = (
                f"floor {floor} exceeds every rival ceiling "
                f"({'none' if rival is None else rival[1]}); winner list agrees"
            )
        proposed = decision in ("supported", "supported_if_same_person")
        out.append(
            {
                **{k: seat[k] for k in KEY},
                "block": seat["block"],
                "unit": seat["unit"],
                "winner_note": seat["winner_note"],
                "candidate_rows": len(rows),
                "leader_sr_no": leader,
                "leader_name": members[0]["candidate_name"],
                "leader_floor": floor,
                "rival_sr_no": None if rival is None else rival[2],
                "rival_ceiling": None if rival is None else rival[1],
                "leader_variants": " | ".join(f"{n} / {f}" for n, f in variants),
                "wcl_rows": len(names),
                "wcl_names": " | ".join(names),
                "decision": decision,
                "proposed_sr_no": leader if proposed else None,
                "proposed_winner": members[0]["candidate_name"] if proposed else None,
                "reason": reason,
                "review_status": "unreviewed",
            }
        )
    return out
