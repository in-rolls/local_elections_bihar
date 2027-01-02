"""Compare the two Bihar 2006 mukhiya sources using the published name links."""

import argparse
import hashlib
import logging
from pathlib import Path

import pandas as pd

from local_elections_bihar.paths import DATA

PLACE = ["district", "block", "gram_panchayat"]
LOCATOR = ["source_path", "source_sheet", "source_row"]
CODES = ["district_code", "block_code", "unit_code"]
LOGGER = logging.getLogger(__name__)


def unique(frame, columns):
    if frame.duplicated(columns).any():
        raise ValueError(f"Repeated key: {columns}")


def reviewed_links(links, decisions, seats, roster):
    """Replace a machine proposal only when its audited endpoints still exist."""
    unique(links, ["ugp"])
    unique(links, PLACE)
    unique(seats, LOCATOR)
    unique(roster, ["ugp"])
    original = links.set_index("ugp")
    returns = seats.set_index(LOCATOR)
    names = roster.set_index("ugp")
    unique(decisions, ["ugp"])
    unique(decisions, LOCATOR)
    overrides = []
    for row in decisions.to_dict("records"):
        ugp = row["ugp"]
        previous = original.at[ugp, "gram_panchayat"] if ugp in original.index else ""
        official = returns.loc[tuple(row[c] for c in LOCATOR)]
        if (
            names.at[ugp, "gram_panchayat"] != row["roster_gp"]
            or previous != row["previous_gp"]
            or official["gram_panchayat"] != row["official_gp"]
        ):
            raise ValueError(f"Reviewed endpoints changed for roster ID {ugp}")
        overrides.append(
            {"ugp": ugp, **official[PLACE].to_dict(), "link_basis": "reviewed_place"}
        )
    out = pd.concat(
        [links.loc[~links.ugp.isin(decisions.ugp)], pd.DataFrame(overrides)],
        ignore_index=True,
    )
    unique(out, PLACE)
    unique(out, ["ugp"])
    return out


def reconcile(data: Path = DATA):
    release = data / "release"
    seats = pd.read_parquet(
        release / "2006/seats.parquet",
        filters=[("office", "=", "mukhiya")],
        columns=LOCATOR
        + PLACE
        + ["source_document", "reserved_caste", "reserved_woman"],
        dtype_backend="pyarrow",
    )
    roster = pd.read_parquet(release / "2006/reservations.parquet")
    links = pd.read_parquet(
        release / "linkage/mukhiya_2006_sharan.parquet",
        columns=["ugp", *PLACE, "name_share", "link_basis"],
    )
    decisions = pd.read_csv(
        data / "manual/crosswalks/mukhiya_2006_places.csv", keep_default_na=False
    )
    links = reviewed_links(links, decisions, seats, roster)
    if not links.ugp.isin(roster.ugp).all():
        raise ValueError("A 2006 name link has no research-roster endpoint")
    # Some legacy links contain a missing block on both sides. Preserve them for
    # review, but never count them as a geographically located official return.
    official = seats.merge(links[["ugp", *PLACE]], on=PLACE, how="left", validate="m:1")
    official["ugp"] = official.ugp.astype("Int32")
    counts = official.ugp.value_counts()
    if not links.ugp.isin(counts.index).all():
        raise ValueError("A 2006 name link has no official return")
    roster = roster.merge(
        links.rename(columns={"link_basis": "basis_2006", "name_share": "share_2006"})[
            ["ugp", "basis_2006", "share_2006"]
        ],
        on="ugp",
        how="left",
        validate="1:1",
    )
    roster["official_rows"] = roster.ugp.map(counts).fillna(0).astype("int16")
    roster["official_match"] = "single_return"
    roster.loc[roster.official_rows.eq(0), "official_match"] = "unlinked"
    missing = official.loc[official.block.isna(), "ugp"].dropna()
    roster.loc[roster.ugp.isin(missing), "official_match"] = "missing_block"
    roster.loc[roster.official_rows.gt(1), "official_match"] = "repeated_place"

    later = pd.read_parquet(
        release / "linkage/mukhiya_2006_2016.parquet",
        columns=["ugp", *CODES, "gp_2016", "name_share", "link_basis"],
    ).rename(columns={"name_share": "share_2016", "link_basis": "basis_2016"})
    unique(later, CODES)
    if not later.ugp.isin(roster.ugp).all():
        raise ValueError("A 2016 name link has no roster endpoint")
    frame = pd.read_parquet(
        release / "2016/seats.parquet",
        filters=[("office", "=", "mukhiya")],
        columns=[*CODES, "status"],
    )
    # Repeated codes elsewhere in the frame are irrelevant unless a published
    # link actually uses them.
    targets = later.merge(frame, on=CODES, how="left", validate="1:m")
    unique(targets, ["ugp"])
    if targets.status.isna().any():
        raise ValueError("A 2016 name link has no unique seat in the official frame")
    roster = roster.merge(
        targets.rename(columns={"status": "form_status_2016"}),
        on="ugp",
        how="left",
        validate="1:1",
    )
    labels = roster.set_index("ugp")
    research_caste = official.ugp.map(labels.reserved_caste).astype("string")
    # This equivalence is used only for the comparison. Both source labels survive.
    official["caste_agrees"] = official.reserved_caste.replace({"BC": "EBC"}).eq(
        research_caste
    )
    official["woman_agrees"] = official.reserved_woman.eq(
        official.ugp.map(labels.reserved_woman).astype("Int8")
    )
    return roster.sort_values("ugp"), official.sort_values(LOCATOR)


def pooled_links_v080(master, roster):
    """Recover the exact historical link cohort from the published download."""
    inputs = {
        "master_bihar.parquet": (
            "da5e4443c15a5290d8616dda842e0d660fc2ba0fb33c5cb8ed4bc4ddeec0626c"
        ),
        "supplemental_seat_links.parquet": (
            "ac60a03adf9e6420a44154638efa80143485a734453399b8eec78aaed7b2f7be"
        ),
    }
    for name, expected in inputs.items():
        with (master / name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Expected local_elections v0.8.0: {name}")
    historical = pd.read_parquet(
        master / "master_bihar.parquet",
        filters=[
            ("source_path", "=", "data/release/2006/gp_head_reservations.parquet")
        ],
        columns=[*PLACE, "row_id"],
    ).rename(columns={"row_id": "from_row_id"})
    keys = historical.merge(roster[["ugp", *PLACE]], on=PLACE, validate="1:1")
    if len(keys) != len(historical) or len(keys) != len(roster):
        raise ValueError("The two roster editions cover different places")
    links = pd.read_parquet(
        master / "supplemental_seat_links.parquet",
        filters=[
            ("source_path", "=", "data/release/linkage/mukhiya_2006_2016.parquet")
        ],
        columns=["from_row_id", "to_row_id"],
    )
    unique(links, ["to_row_id"])
    out = links.merge(
        keys[["ugp", "from_row_id"]], how="left", on="from_row_id", validate="1:1"
    )
    linked = set(roster.loc[roster.basis_2016.notna(), "ugp"])
    if out.ugp.isna().any() or not set(out.ugp) <= linked or len(out) != 7578:
        raise ValueError("Former pooled links do not resolve to state roster IDs")
    endpoints = pd.read_parquet(
        master / "master_bihar.parquet",
        filters=[("year", "=", 2016), ("tier", "=", "gp_head")],
        columns=["row_id", "district", "block", "gp_no"],
    ).rename(columns={"row_id": "to_row_id"})
    checked = out.merge(endpoints, on="to_row_id", validate="1:1").merge(
        roster[["ugp", *CODES]], on="ugp", validate="1:1"
    )
    if len(checked) != len(out):
        raise ValueError("A former pooled link is missing its 2016 endpoint")
    for field, code in zip(["district", "block", "gp_no"], CODES, strict=True):
        # Pooled geography prints the code before the place name.
        if not checked[field].str.split(" - ").str[0].eq(checked[code]).all():
            raise ValueError(f"2016 endpoint differs on {code}")
    return out[["ugp", "from_row_id", "to_row_id"]].sort_values("ugp")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--pooled-v080",
        type=Path,
        help="data/master in the unpacked local_elections v0.8.0 archive",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    roster, official = reconcile()
    labels = [
        "ugp",
        "official_match",
        "block",
        "gram_panchayat",
        "reserved_caste",
        "reserved_woman",
        "basis_2006",
        "share_2006",
    ]
    differs = official.caste_agrees.eq(False) | official.woman_agrees.eq(False)
    review = official.loc[differs.fillna(False)].merge(
        roster[labels], on="ugp", validate="m:1", suffixes=("_official", "_roster")
    )
    out = DATA / "checks/mukhiya_2006"
    out.mkdir(exist_ok=True, parents=True)
    if args.pooled_v080:
        old = pooled_links_v080(args.pooled_v080, roster)
        old.to_parquet(out / "pooled_links_v0_8_0.parquet", index=False)
    for name, table in [("roster", roster), ("official_returns", official)]:
        table.to_parquet(out / f"{name}.parquet", index=False)
    review.sort_values("ugp").to_csv(out / "reservation_disagreements.csv", index=False)
    LOGGER.info(
        "%d roster seats, %d official returns, %d differing rows",
        len(roster),
        len(official),
        len(review),
    )


if __name__ == "__main__":
    main()
