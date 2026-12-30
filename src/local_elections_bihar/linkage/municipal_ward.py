"""Link municipal wards of 2017 to 2022 by ward label (Patna only so far).

    python -m local_elections_bihar.linkage.municipal_ward

A link says the label is the same, not that the boundary is.
"""

import json
from collections import Counter

import pyarrow as pa
import pyarrow.parquet as pq

from local_elections_bihar.paths import RELEASE

LINK = "municipal_corporation_ward_2017_2022.parquet"


def wards(release, year):
    return pq.read_table(release / str(year) / "winners.parquet").to_pylist()


def link(earlier, later):
    before = {r["ward_id"]: r for r in earlier}
    if set(before) != {r["ward_id"] for r in later}:
        raise ValueError("Ward labels differ between 2017 and 2022")
    return [
        {
            "ward_id": r["ward_id"],
            "year_from": 2017,
            "year_to": 2022,
            "women_reserved_from": before[r["ward_id"]]["is_women_reserved"],
            "women_reserved_to": r["is_women_reserved"],
            "category_from": before[r["ward_id"]]["reservation_category"],
            "category_to": r["reservation_category"],
            "ward_label_link_basis": "2017_22abc_labels_and_2022_ui_aliases_73_74_75",
            "boundary_equivalence_verified": False,
            "post_quota_open_transition": before[r["ward_id"]]["is_women_reserved"]
            and not r["is_women_reserved"],
        }
        for r in later
    ]


def build(release=RELEASE):
    links = link(wards(release, 2017), wards(release, 2022))
    out = release / "linkage"
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(links), out / LINK)
    changes = Counter(
        f"{int(r['women_reserved_from'])}->{int(r['women_reserved_to'])}" for r in links
    )
    print(json.dumps({"wards": len(links), "women_reserved": dict(changes)}))


if __name__ == "__main__":
    build()
