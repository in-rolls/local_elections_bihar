# Released tables

Open the election year, then the kind of record. Everyone who won in 2016 is in
`2016/winners.parquet`, one row per winner; the `office` column says which office.

| Year | `seats` | `candidates` | `winners` | `reservations` | Covers |
| --- | :---: | :---: | :---: | :---: | --- |
| 2001 | | | ✓ | | Mukhiya |
| 2006 | ✓ | | ✓ | ✓ | Seats: six panchayat offices. Winners: mukhiya and sarpanch. Reservations: mukhiya |
| 2011 | | | ✓ | | Mukhiya, 23 districts |
| 2016 | ✓ | ✓ | ✓ | | Six panchayat offices |
| 2017 | | ✓ | ✓ | | **Patna city wards only** |
| 2021 | ✓ | ✓ | ✓ | | Six panchayat offices |
| 2022 | | | ✓ | | **Patna city wards only** |

A blank means there is no separate table. In 2006 and 2016, `seats` also carries the
reservation; in 2011, 2017 and 2022, `winners` does.

2021 has more tables than the other years:

- `byelection_*`: by-elections of 2023 and 2025 for seats of the 2021 term.
- `term_feed_winners`, `term_feed_reservations`: the portal's undated lists of current
  office holders and reservations. They are not verified for the 2021 election.
- `result_rows`: the portal's result lines, before they are added up by candidate.

## The rest of the folder

| Path | Holds |
| --- | --- |
| `linkage/` | The same seat matched across elections |
| `other_sources/` | Second sources for an election the year folders already cover |
| `catalog.csv`, `supplements.csv` | Instructions for the cross-state export; ignore them otherwise |

`other_sources/` has four datasets, each with a README and kept apart so that it is not
counted twice: a Gaya workbook of 2011 winners and runners-up, one 2011 contest from the
Khajuria court judgment, the election commission's 2016 winner list for some blocks, and
2021 candidates' affidavits.

`catalog.csv` lists files such as `2016/gp_head_winners.parquet` that are not stored
here. `make year-first` generates them, under the names every state uses.

Each folder's `MANIFEST.json` defines the columns and records checksums.
