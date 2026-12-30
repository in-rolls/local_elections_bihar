# Pipeline code

Folders are steps. Files are named for the **source** they handle: one publisher's
document series or website system, whose pages one parser can read. A source keeps its
name from step to step, so everything about the 2017 municipal winner lists is in
`collect/sec_ulb_winners_2017.py`, `data/raw/sec_ulb_winners_2017/` and
`parse/sec_ulb_winners_2017.py`.

| Folder | One file per | Reads | Writes |
| --- | --- | --- | --- |
| `collect/` | source | the network | `data/raw/` |
| `parse/` | source | `data/raw/`, `data/manual/` | nothing; returns rows |
| `build/` | election year | rows from `parse/` | `data/release/<year>/` |
| `linkage/` | office | `data/release/<year>/` | `data/release/linkage/` |
| `check/` | check | published tables | `data/checks/`, or a report |
| `common/` | shared tool | | nothing |

- **Place or year in a name** only when the source itself is limited to it. Patna has no
  file of its own: it is a city inside two statewide winner lists.
- **A source too big for one file** becomes a folder: `collect/sec_portal_2021/`.
- **Tools that serve many sources** are named for the tool: `collect/wayback.py`.
- `build/` also holds the table schemas, the fetch log and the README tables.
  `build/release_municipal.py` covers 2017 and 2022 together because it reports
  conflicts between them.
- `build/gaya_2011.py` and `build/winner_list_2016.py` write second sources to
  `data/release/other_sources/`.
- `parse/sec_rosters_2016.py` is the exception that writes: its table is an uncommitted
  input to `check/audit_2016.py`, saved under `.cache/`.
- `affidavits/` is earlier, separate work and does not follow this layout.

## Running it

Run from the repository root. `make` lists the usual commands; any module also runs as
`uv run python -m local_elections_bihar.<folder>.<file>`.

`sources.py` runs a whole year: `make fetch-sources YEAR=2011` restores the originals,
`make parse YEAR=2011` rebuilds the tables, `make verify YEAR=2011` checks them. The steps
are listed in `data/manual/PROVENANCE.json`. Parsing reads saved files and never uses the
network. The `.sh` files under `collect/` run long live collections; they are not checks.

Each year's `MANIFEST.json` records hashes of the code that produced its tables. The 2011,
2016 and 2021 tables predate this layout, so their manifests name the old files.
