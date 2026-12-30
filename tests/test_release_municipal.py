import json
import shutil

import pyarrow.parquet as pq
import pytest

from local_elections_bihar.build import release_municipal as build
from local_elections_bihar.collect import sec_ulb_winners_2017 as source_2017
from local_elections_bihar.common import municipal
from local_elections_bihar.linkage import municipal_ward
from local_elections_bihar.parse import sec_ulb_winners_2017
from local_elections_bihar.paths import RELEASE


def test_complete_offline_build_and_source_conflicts(tmp_path):
    release, checks = tmp_path / "release", tmp_path / "checks"
    build.build(release, checks)
    municipal_ward.build(release)
    rows = []
    for year in (2017, 2022):
        winners = pq.read_table(release / f"{year}/winners.parquet")
        assert winners.num_rows == 75
        assert winners.equals(pq.read_table(RELEASE / f"{year}/winners.parquet"))
        rows += winners.to_pylist()
    assert len({(r["election_year"], r["ward_id"]) for r in rows}) == 150
    assert all(r["is_woman"] is not None for r in rows)
    flagged = [r for r in rows if r["sex_reservation_conflict"]]
    assert [(r["election_year"], r["ward_id"]) for r in flagged] == [(2017, "26")]
    assert flagged[0]["sex_recorded"] == "पुरुष"
    assert not flagged[0]["is_woman"]
    conflicts = json.loads((checks / "source_conflicts.json").read_text())
    assert {r["ward_id"] for r in conflicts["reservation_conflicts"]} == {"32", "35"}
    later = [r for r in rows if r["election_year"] == 2022]
    assert all(r["education_reported"] is None for r in later)
    assert all("not_election_age" in r["age_reference"] for r in later)
    candidates = pq.read_table(release / "2017/candidates.parquet")
    assert candidates.num_rows == 1008
    links = pq.read_table(release / "linkage" / municipal_ward.LINK).to_pylist()
    assert len(links) == 75
    assert all(r["category_from"] == r["category_to"] for r in links)
    assert all(r["women_reserved_from"] == r["women_reserved_to"] for r in links)
    assert not any(r["boundary_equivalence_verified"] for r in links)
    assert not any(r["post_quota_open_transition"] for r in links)


def test_changed_source_rejected_even_after_prior_hash(tmp_path):
    raw = tmp_path / "raw"
    shutil.copytree(source_2017.RAW, raw)
    source = raw / "winners_2017_page1.html"
    municipal.sha(source)
    source.write_bytes(source.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="Source checksum changed"):
        build.build(tmp_path / "release", tmp_path / "checks", raw_2017=raw)


def test_changed_transcription_rejected(tmp_path):
    folder = tmp_path / "manual"
    shutil.copytree(build.ROSTER.parent, folder)
    roster = folder / build.ROSTER.name
    roster.write_text(roster.read_text().replace("1,SC,0,", "1,SC,1,", 1))
    with pytest.raises(ValueError, match="transcription checksum changed"):
        build.build(tmp_path / "release", tmp_path / "checks", roster=roster)


def test_duplicate_frame_rejected_and_sex_not_inferred():
    rows, _ = sec_ulb_winners_2017.rows(source_2017.RAW, build.ROSTER)
    with pytest.raises(ValueError, match="Incomplete or duplicated"):
        municipal.validate_winners([*rows[:-1], rows[0]], 2017)
    page = source_2017.RAW / "winners_2017_page1.html"
    with pytest.raises(ValueError, match="Unrecognized recorded sex"):
        municipal.row(2017, "1", "Name", "", page, 1, {})
    assert [municipal.ward(n) for n in [73, 74, 75]] == ["22A", "22B", "22C"]
