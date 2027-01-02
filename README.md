# Bihar local-election data

Bihar election data [![Bihar election data DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.23092131.svg)](https://doi.org/10.5281/zenodo.23092131) · 2016 source archive [![2016 source archive DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.22852473.svg)](https://doi.org/10.5281/zenodo.22852473)

Seat reservations, candidates and winners for Bihar's rural local governments.
The published data cover the 2016 and 2021 general elections for all six panchayat
offices, subsequent by-elections, partial 2001, 2006 and 2011 collections, and
Patna Municipal Corporation wards in 2017 and 2022.

Each election year has a folder, `data/release/<year>/`, holding one table per kind of
record: `seats`, `candidates`, `winners`, `reservations`. Office is a column. The
[guide to the released tables](data/release/README.md) shows what each year covers.
Files that moved in December 2026 are listed, old path to new, in
[data/relocations.csv](data/relocations.csv).

The [2006 mukhiya reconciliation](data/checks/mukhiya_2006/) traces the research roster to official returns and the 2016 frame, with notice-level evidence for differing reservations.

## Published datasets

Use these Parquet files directly; no raw-data drive or parsing step is needed.
The list is generated from the published files by `make data-summary`.

<!-- datasets:start -->

| File | Rows | Each row represents |
| --- | ---: | --- |
| [release/2001/winners.parquet](data/release/2001/winners.parquet) | 8,426 | Mukhiya elected in 2001, from the SEC's division lists |
| [release/2006/reservations.parquet](data/release/2006/reservations.parquet) | 8,262 | Gram panchayat with its 2006 mukhiya seat reservation, from M. R. Sharan's research file |
| [release/2006/seats.parquet](data/release/2006/seats.parquet) | 209,523 | Seat in the election frame |
| [release/2006/winners.parquet](data/release/2006/winners.parquet) | 14,514 | 2006 mukhiya or sarpanch winner with the SEC's profile (age, education, category, income) |
| [release/2011/winners.parquet](data/release/2011/winners.parquet) | 3,973 | Mukhiya winner reported in a 2011 district PDF (23 districts, including Gaya) |
| [release/2016/candidates.parquet](data/release/2016/candidates.parquet) | 644,865 | Candidate record |
| [release/2016/seats.parquet](data/release/2016/seats.parquet) | 258,095 | Seat in the election frame |
| [release/2016/winners.parquet](data/release/2016/winners.parquet) | 210,717 | Winner record, with determination basis |
| [release/2017/candidates.parquet](data/release/2017/candidates.parquet) | 1,008 | Patna ward candidate, from TCPD-CASI |
| [release/2017/winners.parquet](data/release/2017/winners.parquet) | 75 | Patna ward winner |
| [release/2021/byelection_candidates.parquet](data/release/2021/byelection_candidates.parquet) | 8,449 | Candidate in a by-election round |
| [release/2021/byelection_result_rows.parquet](data/release/2021/byelection_result_rows.parquet) | 4,643 | Source result record in a by-election round |
| [release/2021/byelection_seats.parquet](data/release/2021/byelection_seats.parquet) | 5,749 | Seat in a by-election round |
| [release/2021/byelection_winners.parquet](data/release/2021/byelection_winners.parquet) | 5,749 | Winner in a by-election round |
| [release/2021/candidates.parquet](data/release/2021/candidates.parquet) | 924,708 | Candidate record |
| [release/2021/result_rows.parquet](data/release/2021/result_rows.parquet) | 968,562 | Source result record; see dataset grain |
| [release/2021/seats.parquet](data/release/2021/seats.parquet) | 247,671 | Seat in the election frame |
| [release/2021/term_feed_reservations.parquet](data/release/2021/term_feed_reservations.parquet) | 247,671 | Undated current-term seat-reservation record |
| [release/2021/term_feed_winners.parquet](data/release/2021/term_feed_winners.parquet) | 247,671 | Undated current-term winner-feed record |
| [release/2021/winners.parquet](data/release/2021/winners.parquet) | 244,475 | Winner record, with determination basis |
| [release/2022/winners.parquet](data/release/2022/winners.parquet) | 75 | Patna ward winner |
| [release/linkage/mukhiya_2006_2016.parquet](data/release/linkage/mukhiya_2006_2016.parquet) | 8,057 | Gram panchayat of Sharan's 2006 file linked by name to its 2016 Mukhiya seat |
| [release/linkage/mukhiya_2006_sharan.parquet](data/release/linkage/mukhiya_2006_sharan.parquet) | 7,128 | Gram panchayat of Sharan's 2006 file linked by name to a 2006 mukhiya seat's gram panchayat |
| [release/linkage/mukhiya_2011_2016.parquet](data/release/linkage/mukhiya_2011_2016.parquet) | 3,507 | 2011 Mukhiya winner record linked to its 2016 seat |
| [release/linkage/mukhiya_2016_2021.parquet](data/release/linkage/mukhiya_2016_2021.parquet) | 8,008 | 2016 Mukhiya seat linked to its 2021 seat by name |
| [release/linkage/municipal_corporation_ward_2017_2022.parquet](data/release/linkage/municipal_corporation_ward_2017_2022.parquet) | 75 | Patna ward label in 2017 and 2022; not proof of unchanged boundaries |
| [release/linkage/place_transliterations.parquet](data/release/linkage/place_transliterations.parquet) | 11,240 | Romanization of a Devanagari GP name |
| [release/other_sources/gaya_mukhiya_2011/runner_up_records.parquet](data/release/other_sources/gaya_mukhiya_2011/runner_up_records.parquet) | 337 | Gaya Mukhiya runner-up with GP linked from the companion winner PDF |
| [release/other_sources/gaya_mukhiya_2011/spreadsheet_winner_records.parquet](data/release/other_sources/gaya_mukhiya_2011/spreadsheet_winner_records.parquet) | 330 | Gaya Mukhiya winner with GP and block (Excel) |
| [release/other_sources/sec_winner_list_2016/winner_list_records.parquet](data/release/other_sources/sec_winner_list_2016/winner_list_records.parquet) | 1,682 | Mukhiya winner row from the SEC winner list for a block with a no-record or no-winner seat |

<!-- datasets:end -->

The [Khajuria judgment transcription](data/release/other_sources/khajuria_judgment_2011/) supplies eleven
candidates and their votes for one 2011 contest. Its CSV is the manually reviewed
input, with source references in its manifest.

For **2011**, start with `release/2011/winners.parquet`: winner
names and seat-reservation labels transcribed from district PDFs, including Gaya.
Every published row has district, block, GP and winner name. Exact content
repeats and records with unresolved locations are excluded; other repeated seat
labels remain flagged.

The [Gaya files](data/release/other_sources/gaya_mukhiya_2011/) add workbook winners with GP labels and
runner-up records whose GP labels are **inferred from the companion winner PDF**.
The runner links require matching serials, blocks and exact reservation text
throughout both reports, with corroborating GP headings. Each row records the
link basis and its sources. Workbook and PDF winner claims remain separate.

The [2021 reservation comparison](data/checks/reservations_2021/) retains supporting
records and unresolved differences. Existing [affidavit work](data/release/other_sources/affidavits_2021/README.md)
is separate; further collection and extraction are deferred.

## Columns and limitations

Each dataset's `MANIFEST.json` contains its column definitions, missing-value
conventions, source references, file hashes and validation findings. Original
values remain beside parsed or normalized values where applicable. Missing is
not zero, male, unreserved or an inferred winner.

- **2011:** Mukhiya winner lists from 23 districts, not statewide candidate
  coverage. The district collection already includes Gaya's PDF records. The
  workbook winners remain separate pending review of extracted-name differences.
  Runner GP links are inferred and explicitly labeled. Records with unresolved
  locations or missing names are excluded, as are exact content repeats. Other
  repeated seat labels remain flagged; counts are not verified unique seats.
- **2016:** Election-specific reservation labels are available. Some source
  geography codes identify multiple seats; ambiguity is retained in the tables.
  405 Mukhiya seat codes have no results record. Of the 54 codes with rows
  but no derived winner, 13 are marked vacant and 41 are unresolved
  (40 with conflicting entries for a serial number and one tied vote).
  The SEC's [winner list](data/release/other_sources/sec_winner_list_2016/README.md) fills 8 of
  the 405 and gives evidence for reviewing the 41; it is kept separate from
  `winners.parquet`.
- **2021:** Election results and undated current-term feeds are distinct.
  Snapshot reservation labels are not verified assignments for the 2021 election
  or its by-elections. `result_rows` retains the source result grain; it is not
  an additional candidate roster.
- **Winners:** `winner_basis` distinguishes source flags from derivations such
  as uncontested or sole-candidate outcomes. A current occupant does not replace
  the recorded election winner.
- **Across years:** [Mukhiya seat links](data/release/linkage/README.md) join 2016 to 2021
  and 2011 to 2016 by GP name within block. They are research crosswalks, not
  official identifiers or proof of unchanged boundaries.

See the [generated data summary](data/README.md#data-summary) for record counts,
source inputs and processing chains, and [source provenance](data/manual/PROVENANCE.json)
for acquisition, dating evidence and unresolved issues.

## Use

```python
import polars as pl

seats = pl.read_parquet("data/release/2016/seats.parquet").filter(
    pl.col("office") == "mukhiya"
)
winners = pl.read_parquet("data/release/2016/winners.parquet").filter(
    pl.col("office") == "mukhiya"
)
```

`make verify` checks the published datasets for all three years locally. Parsing or
collecting sources is optional and explicit; the [pipeline guide](src/local_elections_bihar/README.md)
lists the commands. `make check` runs local code checks and tests.

## Sources and reproduction

Original SEC responses, PDFs and workbooks are kept separately from published
tables under `data/raw/<year>`. The [data guide](data/README.md) lists the
required originals, public availability and ordered processing commands.
`make parse YEAR=2011` runs the 2011 pipeline; substitute 2016 or 2021 as needed.
Published tables can be used without downloading originals.

[Zenodo 23092132](https://doi.org/10.5281/zenodo.23092132) preserves the sixteen
Parquets, required-source archives and matching code and documentation.
Run `make fetch-sources YEAR=2011` before parsing to download and verify that year's
originals. Archive URLs and checksums are defined in
[data/manual/PROVENANCE.json](data/manual/PROVENANCE.json).

## Scope and collection priorities

Recover seat reservations, contestants and election outcomes for the six directly
elected panchayat offices, across general elections and by-elections. Municipalities,
indirect leadership, turnout, polling logistics and further affidavit work are
outside the current task. Retain partial sources with explicit limits.

## Citation and license

Cite [Zenodo 23092132](https://doi.org/10.5281/zenodo.23092132) and identify the
files used. The separate historical 2016 deposit remains
[Zenodo 22852474](https://doi.org/10.5281/zenodo.22852474).
Code is [MIT licensed](LICENSE), including attribution for Ravi Taak's Kruti Dev
mapping. Election records were published by the Bihar State Election Commission;
no blanket data license is asserted for all collections.

## 🔗 Adjacent Repositories

- [in-rolls/local_elections_uttarakhand](https://github.com/in-rolls/local_elections_uttarakhand) — Data on Local Elections from Uttarakhand
- [in-rolls/local_elections_up](https://github.com/in-rolls/local_elections_up) — UP Local Election Data --- GP and ULB. Seat reservation, winner, and candidates for some elections
- [in-rolls/local_elections_kerala](https://github.com/in-rolls/local_elections_kerala) — Kerala Local Government Seat Reservation Data and Winner Attributes
- [in-rolls/local_elections_rajasthan](https://github.com/in-rolls/local_elections_rajasthan) — Rajasthan GP Election Reservation Status and Results for 2020--2022
- [in-rolls/electoral_rolls_bihar_2020](https://github.com/in-rolls/electoral_rolls_bihar_2020) — Bihar Electoral Rolls 2020

_Powered by [Adjacent](https://github.com/gojiplus/adjacent)_

<!-- adjacent:end -->

## Maintenance

This is a point-in-time data collection; see the [shared maintenance policy](https://github.com/soodoku/data-repos#maintenance-policy). Run the affected parser tests when code changes and the relevant data validators when inputs or outputs change. Full-data checks and publication are explicit operations. Routine edits do not require hosted CI, Docker, a Python-version matrix, Preen or pre-commit.

## Year-first export

The files named in the catalog's `path` column are generated, not stored here.
[The catalog](data/release/catalog.csv) lists one table per election year, office
and record type, under the names every state uses. The `path` is relative to the export. The `source_table` is
relative to this repository. See this repository's source descriptions for coverage.
[Other published tables](data/release/supplements.csv) remain available with
their checksums and reasons for separate treatment.

Run `make year-first OUT=/path/to/new-directory` with the national
`local_elections` package on the Python path. Use Python 3.12+ and the national
PyArrow pin (23.0.1). For a source checkout, set
`PYTHONPATH=/path/to/local_elections/src` before running Make.
The export runs offline and requires a new output directory.
The catalog's `where` column maps source fields to lists of accepted values.
Every source row must be selected exactly once within its table. Where the local
tier differs from the national code, `tier_source` retains the original value.
See the national repository's `docs/state_repositories.md` for the vocabulary.
The current-term feeds have no verified poll year. By-election years come from
the phase field. Post 3 is Mukhiya and post 4 is Sarpanch of the village court.
