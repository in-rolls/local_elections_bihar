# Seat links across elections

Research crosswalks between Mukhiya seats of the 2011, 2016 and 2021 general
elections, and between the two sources for 2006. A link states that two GP names
agree inside blocks that a reviewed crosswalk treats as the same. It does not
establish that boundaries are unchanged, and it is not an official identifier.

| File | Row | Key |
| --- | --- | --- |
| `mukhiya_2016_2021.parquet` | 2016 seat linked to a 2021 seat | `district_code, block_code, unit_code` and `unit_id_2021`, each unique |
| `mukhiya_2011_2016.parquet` | 2011 winner record linked to a 2016 seat | `record_id_2011` and the 2016 key, each unique |
| `mukhiya_2006_2016.parquet` | GP of M. R. Sharan's 2006 reservation file linked to a 2016 seat | `ugp` and the 2016 key, each unique |
| `mukhiya_2006_sharan.parquet` | GP of M. R. Sharan's 2006 reservation file linked to the GP of a 2006 mukhiya seat | `ugp` and `district, block, gram_panchayat`, each unique |
| `municipal_corporation_ward_2017_2022.parquet` | Patna ward label in 2017 and 2022, with both reservations; the label matches, but the boundary was not checked | `ward_id` |
| `place_transliterations.parquet` | Devanagari GP name and its romanization | `native` |

Join `mukhiya_2016_2021` to `release/2016/seats.parquet` on the 2016 key, and to the 2021
tables on `unit_id`. Join `mukhiya_2011_2016` to
`release/2011/winners.parquet` on `record_id`.

Join `mukhiya_2006_2016` to `release/2006/reservations.parquet` on `ugp` and to
`release/2016/seats.parquet` on the 2016 key. That puts the 2006 reservation on the
codes the 2011 and 2021 links use, and it is the link to prefer.

Join `mukhiya_2006_sharan` to `release/2006/reservations.parquet` on `ugp`, and
to the mukhiya rows of `release/2006/seats.parquet` on `district, block, gram_panchayat`.
The 2006 workbooks print some gram panchayats twice, so that join can return more than
one seat.

For comparisons of official 2006 returns with the research roster, use the [reviewed reconciliation](../../checks/mukhiya_2006/). It flags repeated returns and incomplete geography in these machine-generated links.

## How the links are made

No council identifier survives between elections, and the sources print names in two
scripts. Each link follows the same steps:

1. **Compare only inside reviewed blocks.** Every block heading maps to 2016 blocks in
   [`blocks_to_2016.csv`](../../manual/crosswalks/blocks_to_2016.csv). One heading can
   cover several: the 2011 report's Mairwa includes councils of Nautan and Ziradei.
2. **Set filler aside.** "Gram panchayat", a closing पं0, and the serial a list prints
   before every name.
3. **Put both names in one form.** One set of digits, one script by a fixed letter table,
   and the sources' typing habits (ॉ for ाँ, ङ for ड़, a vowel sign printed before its
   letter). A closing Roman numeral of two or more letters after a hyphen is a number.
   Any other counts only if the block has the same name with another number, or with none.
4. **Compare numbers and qualifiers exactly.** `Dariyapur-1` never meets `दरियापुर-2`,
   north never meets south, and Kalan never meets Khurd. They are read when glued to the
   name (`ALAMNAGARSOUTH`, `Tiyarakhurd`) or shortened (म0, `kla`).
5. **Score the spelling.** Each letter change costs what it is worth in official
   Hindi–English name pairs: v/w or a dropped "a" costs little, k/r a lot. Every matching
   letter adds evidence, so short names need a closer match.
6. **Require a clear winner from both sides.** Each council must be the other's best
   candidate, by at least 1 in log odds. A losing council never gets its second choice.
7. **Apply reviewed exceptions** from
   [`mukhiya_exceptions.csv`](../../manual/crosswalks/mukhiya_exceptions.csv).

`name_log_odds` is the spelling score: the log of how much likelier the two spellings are
for one name than for two unrelated names. `name_share` divides it by the best score the
shorter name could reach. `link_basis` says what the link rests on:

- `name`: `name_share` is at least 0.3, and neither name has a word, number or direction
  that the other lacks.
- `name_and_wards`: the name alone falls short, and both years have the same number of
  ward seats. Only 2016–2021 has ward counts on both sides.
- `reviewed`: a listed exception.

Pairs that win on both sides without enough evidence, and ties, are in
[`mukhiya_links_to_review.csv`](../../checks/mukhiya_links_to_review.csv) with the reason.

The steps are in [`linkage/places.py`](../../../src/local_elections_bihar/linkage/places.py).
[`linkage/letter_costs.py`](../../../src/local_elections_bihar/linkage/letter_costs.py)
learns the costs from Local Government Directory names in eight Hindi-speaking states,
without Bihar. The winner rule is [preclink](https://github.com/finite-sample/preclink)'s.
`gp_latin` columns are [indicate](https://pypi.org/project/indicate/) romanizations for
display and play no part in the link.

## Checks

Reservations play no part in any link, and the law gives a seat the same reservation for
two consecutive elections: 2006 and 2011, then 2016 and 2021
(Bihar Panchayat Raj (Amendment) Act, 2009, section 4). A
right link should therefore carry the same caste and women's reservation.

| Link | Compared with | Same | Random pairing |
| --- | --- | ---: | ---: |
| 2016–2021 | Reservation in the other year, 7,765 councils | 97.3% | 24.4% |
| 2016–2021, `name` links | Ward count in the other year | 97.4% | 16.2% |
| 2006–2016 and 2011–2016 | Women's reservation in 2006 and 2011, 2,362 councils | 98.2% | 50.0% |
| 2006–2016 and 2011–2016 | Caste reservation in 2006 and 2011, 2,707 councils | 98.2% | 54.7% |
| 2006, both sources | Caste and women's reservation, 361 Madhubani councils | 97.0% | 25.9% |

These shares are not error rates. A right link can disagree because a source is wrong or
the seat changed.

To measure wrong links directly, half the councils on each side of 2016–2021 were hidden,
so that many had no true partner left. Using names alone, 0.3% of the links made were
wrong, against 0.8% for the matcher used before January 2027. "Wrong" here means a link
that neither matcher makes from the full lists. `python -m
local_elections_bihar.check.mukhiya_links hide` repeats the test. The cutoffs were chosen on
2016–2021, and Bihar is the only state tested.

`MANIFEST.json` records input and output hashes, cutoffs, package versions and these
checks. `make verify-linkage` re-checks hashes and one-to-one keys.

## What is not linked

- **2016–2021:** 392 of 8,400 2016 seats and 59 of 8,067 2021 seats. Two 2016 seats whose
  form code names two councils (Siwan, Ziradei 10) are excluded.
- **2011–2016:** 222 of 3,729 records. Records with repeated seat labels are excluded.
- **2006–2016:** 205 of Sharan's 8,262 councils.
- **2006, both sources:** 1,134 of Sharan's 8,262 councils. The 2006 workbooks are short in
  some districts (Begusarai prints 107 seats against Sharan's 217).

Unlinked rows are absent from the files, not matched to a null.

## Rebuild

```sh
# Only to romanize names a new source adds. Earlier readings are kept, and the run
# refuses an indicate other than the one recorded in place_transliterations.json.
uv run --group transliterate --with "indicate==0.10.0" \
  python -m local_elections_bihar.linkage.mukhiya transliterate
make linkage
# Only to learn the letter costs again, from in-rolls/lgd data/release/lgd_gram_panchayats.parquet
uv run python -m local_elections_bihar.linkage.letter_costs lgd_gram_panchayats.parquet
```
