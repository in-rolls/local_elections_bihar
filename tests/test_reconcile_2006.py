"""Check the reviewed crosswalk against the retained returns and roster."""

import pandas as pd

from local_elections_bihar.linkage.reconcile_2006 import LOCATOR, reconcile
from local_elections_bihar.paths import DATA


def test_returns_and_missing_reservations_survive_the_join():
    roster, official = reconcile()
    seats = pd.read_parquet(
        DATA / "release/2006/seats.parquet",
        filters=[("office", "=", "mukhiya")],
    )
    source = seats.sort_values(LOCATOR)
    for col in [*LOCATOR, "reserved_caste", "reserved_woman"]:
        pd.testing.assert_series_equal(
            official[col].reset_index(drop=True).convert_dtypes(),
            source[col].reset_index(drop=True).convert_dtypes(),
            check_dtype=False,
        )
    assert len(official) == 8013 and len(roster) == 8262
    assert official.ugp.isna().sum() == 1016
    assert roster.official_rows.sum() == official.ugp.notna().sum()
    assert official.loc[official.reserved_woman.isna(), "woman_agrees"].isna().all()
    assert official.loc[official.ugp.isna(), "caste_agrees"].isna().all()


def test_notice_review_and_repeated_returns():
    _, returns = reconcile()
    reviewed = {3632: "अरे र उत्तरी", 3633: "अरे र दक्षिण", 3666: "भैरवा", 3708: "वोरहर"}
    for ugp, name in reviewed.items():
        assert returns.loc[returns.ugp.eq(ugp), "gram_panchayat"].tolist() == [name]
    kalapatti = returns.loc[returns.ugp.eq(3940)]
    assert set(kalapatti.woman_agrees) == {False, True}
