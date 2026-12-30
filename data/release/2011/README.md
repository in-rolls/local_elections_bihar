# District Mukhiya winner reports

[winners.parquet](winners.parquet) contains **3,973 located, named winner records from 23 district reports**, including 3,972 nonblank reservation labels. The parser reads 4,320 source rows across 311 pages, excludes 47 rows without a recoverable block or GP, and removes 300 exact content repeats. These reports came from the historical 2011 handoff collection. Both `collection_year` and `election_year` are 2011. The maintainer identified the reports as 2011, noting that “पूर्व निर्वाचित” refers to prior service in 2001 and 2006. The [source provenance](../../manual/PROVENANCE.json) preserves that confirmation and its scope. Every published row has district, block, GP and winner name. These remain source reports, not a verified statewide seat roster.

The table includes 338 primary Gaya PDF winner records. [Gaya workbook and runner-up records](../other_sources/gaya_mukhiya_2011/README.md) are separate source lists. The explicitly dated Gaya workbook supplies 330 named winners with GP and block labels (one blank-name source row is excluded) and remains separate pending review of extracted name differences. The [Khajuria judgment transcription](../other_sources/khajuria_judgment_2011/README.md) independently supports one reported winner's 2011 election, without dating the whole report or its reservation labels.

## Contents and limits

Each record preserves panchayat and block labels, winner and relative names, seat reservation, candidate category, gender, age and other printed attributes. Seat reservation and candidate category are separate columns. No votes or losing candidates occur in these winner reports. Record IDs identify source rows, not verified unique people or seats.

- [coverage.csv](coverage.csv): district counts and extraction gaps. Coverage varies sharply: Jamui has only 17 records. District presence does not imply complete district coverage.
- [reservation_labels.csv](reservation_labels.csv): every distinct raw label, its frequency and conservative recodes. 3,086 records have a mapped reservation category; 2,722 have explicit female/other reservation status. BC and EBC remain distinct as written. Bare abbreviations such as `अनु0` are ambiguous and remain unmapped. An unreserved category alone does not establish whether a seat was reserved for women.
- [issues.csv](issues.csv): four cells with unresolved glyph ordering are null, with source location and diagnostic text retained. Other invalid numeric fields also receive receipts. Empty source cells remain empty raw strings; null raw cells denote decoding failures.
- **Location exclusions:** 46 source rows have unreadable block headings (Begusarai 6, Madhubani 22, Saran 3, Siwan 15), and Bhojpur serial 16 has a blank GP cell. The inspected headings render as boxes; the available Siwan alternate-winner and runner reports have the same problem. Residential addresses do not establish the office location. These 47 rows are excluded and located in `issues.csv` for later recovery. No previous-page block is carried forward.
- **Repeated records:** 300 rows repeat every decoded source cell and the block label within the same PDF, including 151 in Saharsa. Only the first occurrence is published. Rows with decoding failures are not treated as exact repeats. Different records sharing a literal block/GP label remain in the output with `seat_label_repeated`; they are not silently collapsed into one winner. Published `source_serial` values can therefore have gaps. Neither serials nor `record_id` are official seat identifiers.
- [MANIFEST.json](MANIFEST.json): columns, types and missing-value meanings. Ages outside 18–120 are null in the numeric column and preserved as printed in `age_raw`. Gender uses only explicit source labels, never names.

## Reproduce and check

Originals are read from `data/raw/2011/reports/`. See [PROVENANCE.json](../../manual/PROVENANCE.json) for their origins and availability. With the originals restored:

```sh
uv sync --frozen --group dev
uv run python -m local_elections_bihar.build.release_2011
```

`make parse-2011` regenerates these district records and the Gaya workbook/runner tables. Parsing works offline. [MANIFEST.json](MANIFEST.json) fingerprints all 23 original PDFs and the parser/map inputs, declares the nullable schema, records source/exclusion/output counts and fingerprints the output files. Each row also contains the original file hash, one-based PDF page, printed serial and bounding box in PDF points.

The parser repairs embedded Hindi font maps in memory and reads table cells in drawing order; it does not use OCR. Committed glyph maps allow parsing without the proprietary reference font. To independently rederive the maps, the exact SHA-pinned Arial Unicode font is required:

```sh
uv run python -m local_elections_bihar.common.map_fonts \
  --font '/System/Library/Fonts/Supplemental/Arial Unicode.ttf' \
  --glob 'winners/*/*GPM.pdf' --out /tmp/font_map_2011.json
```

All source serials are checked for uninterrupted order within each PDF before publication exclusions. Printed office headings are checked on every page. Sixteen additional records were visually checked against original Bhojpur and Begusarai pages; those field transcriptions are in `tests/fixtures/2011/district_visual_review.csv`, alongside the existing 32-record Gaya review. This limited sample is an extraction regression check, not a population error-rate estimate or independent verification of what the source reports.

Remaining work includes reviewing Gaya name differences, parsing the five other offices and remaining alternate/runner reports, and establishing seat identities from geographic evidence. None of those are silently inferred by this table.
