# Bihar 2006 mukhiya reservation reconciliation

The official returns and M. R. Sharan’s research roster describe overlapping
gram panchayats. Use the official returns for the published election series.
Use these tables to compare the two readings or trace a research link to 2016.

| File | One row per | Key |
| --- | --- | --- |
| [roster.parquet](roster.parquet) | Research-roster entry, including all unmatched entries | `ugp` (8,262 rows) |
| [official_returns.parquet](official_returns.parquet) | Official 2006 mukhiya return, including vacancies and returns without a roster match | `source_path, source_sheet, source_row` (8,013 rows) |
| [reservation_disagreements.csv](reservation_disagreements.csv) | Linked official return on which the two sources differ on caste or women's reservation | Official return key (11 rows) |
| [pooled_links_v0_8_0.parquet](pooled_links_v0_8_0.parquet) | Research-roster entry whose 2016 link appeared in the former national edition | `ugp`, `from_row_id` and `to_row_id` are each unique (7,578 rows) |

## Join and coverage

Join the first two tables on nonmissing `ugp`. Each official return has at most
one roster ID. One roster entry can have several official returns at the same
printed place. Select `official_match == "single_return"` when a single located
endpoint is required. An accepted name match can still be wrong or span a
boundary change.

| Official 2006 endpoint | All roster entries | With a state 2016 link | With a former pooled 2016 link |
| --- | ---: | ---: | ---: |
| One return with district, block, and panchayat | 6,864 | 6,738 | 6,435 |
| One return with block missing | 80 | 78 | 76 |
| Several returns at the linked place | 41 | 40 | 37 |
| No published or reviewed place link | 1,277 | 1,061 | 1,030 |
| **Total** | **8,262** | **7,917** | **7,578** |

Of the 8,013 official returns, 986 have no roster link. Begusarai has 141
unlinked research entries, Samastipur 138, and Pashchim Champaran 126. A
missing link describes the evidence available for the join.

The 2016 state crosswalk links into the commission’s seat frame. The older
national download kept links only when both endpoints had pooled rows. It
lacks 340 of today's state links: 234 whose target form reports `no_record`, and
106 whose target form reports `results`, almost all added in January 2027 when the
matcher learned more spellings of north, south, east and west. One of its links is
no longer in the state crosswalk. The historical link table
preserves the exact national row IDs. Of the 6,435 single-return chains in
that cohort, 6,133 use a within-block match or a notice-reviewed place in
2006 and a within-block match in 2016. These counts measure recoverable
endpoints, not match accuracy. [Former pooled edition](https://github.com/in-rolls/local_elections/releases/tag/v0.8.0)

## Reservation comparison

Only Madhubani’s result notices state the 2006 mukhiya seat reservation.
Of the **345** roster entries linked to one located return with both labels,
**335 agree on both fields**. Five differ only on caste, four only on the
women’s reservation, and one on both. For example, the official Chikna
notice prints अनारक्षित (unreserved by caste), while the research file
records SC. The printed rows and the original Stata flags were checked for
the disagreement list. Retain both readings. The remaining disagreement
does not by itself identify which source or name link caused it.

The eleventh CSV row is Kalapatti. Two official returns share its place key
and give different women’s reservations. Both are in the official table.
The disagreement list includes the differing return and marks it
`repeated_place`. Neither return enters the 345-pair comparison.

Four [reviewed links](../../manual/crosswalks/mukhiya_2006_places.csv) correct
two earlier district-wide proposals. Benipatti’s notices name Arer South on page 28
and Arer North on page 29. Until January 2027 the crosswalk paired those returns with
Bhairba in Bisfi and Borhar in Harlakhi. The two villages have their own
returns on Bisfi page 24 and Harlakhi page 22. The corrections use the
printed place and block, independently of the reservation. The
[name links and their methods](../../release/linkage/) no longer make either pair.

## Fields and reproduction

- In each table, `district`, `block`, `gram_panchayat`, `reserved_caste`,
  `reserved_woman` and source locators belong to that table’s source.
  In the CSV the suffixes identify the source. The official sheet for a
  district notice identifies the PDF page. The row is the parser’s source
  line, which can differ from the printed serial.
- `caste_agrees` compares the two source categories, treating official BC
  and roster EBC as comparable for this check. `woman_agrees` compares
  the two published 0/1 flags. Either comparison is null if its inputs
  are missing. The 7,622 SEC profile rows omit the seat reservation.
- In the roster, `official_rows` counts linked source records and
  `official_match` gives one of the four dispositions in the table above
  (`single_return`, `missing_block`, `repeated_place`, `unlinked`).
  `pass_2006` and `pass_2016` record the geographic scope of each name
  match. `score_2006` and `score_2016` carry the original matcher scores.
  A `reviewed_place` link has no machine score. The 2016 endpoint is
  `district_code, block_code, unit_code` within office `mukhiya`.
  `gp_2016` and `form_status_2016` describe that endpoint.
- To recover the 7,578-link cohort, join the historical link table to
  `roster.parquet` on `ugp`. For the 6,435 single-return chains, filter on
  `official_match` before joining to `official_returns.parquet`.

From the Bihar checkout, rebuild the comparison from the retained state inputs:

```sh
uv run python -m local_elections_bihar.check.mukhiya_2006
```

To also recreate the historical lookup, pass `--pooled-v080 PATH/data/master`
from the unpacked v0.8.0 national archive. The [builder](../../../src/local_elections_bihar/check/mukhiya_2006.py)
checks those two source files against their published hashes.
