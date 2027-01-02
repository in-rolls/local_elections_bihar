# Reviewed crosswalks

| File | Row | Use |
| --- | --- | --- |
| [blocks_to_2016.csv](blocks_to_2016.csv) | A source's block heading and a 2016 block it covers | Councils are compared only inside these blocks |
| [districts_to_2016.csv](districts_to_2016.csv) | A source's district heading and its 2016 code | Evidence for the district tables in the linkage code |
| [mukhiya_exceptions.csv](mukhiya_exceptions.csv) | One pair of councils, `same` or `different` | Overrides the name comparison |
| [mukhiya_2006_places.csv](mukhiya_2006_places.csv) | A 2006 roster entry and its official return | Four Madhubani links read from the notices |

Sources are the 2006 research roster, the 2006 SEC return, the 2011 district reports
and the 2021 SEC portal. Claude read and decided these rows in January 2027
(`reviewer` is `claude`). No person has checked them yet.

## Blocks

The evidence is the councils, not the block's name: `names_found_in_block` of the
heading's `names_compared` distinct council names occur in that 2016 block, comparing
consonants only. `python -m local_elections_bihar.check.mukhiya_links blocks` repeats the
check with the spelling scores. `relation`
says how the heading and the block relate:

- `same`: one heading, one block. `basis` marks headings with too few council names to
  tell, where only the block's name supports the row.
- `split`: the heading's councils fall in several 2016 blocks, one row for each.
- `whole_district`: the source prints no usable blocks, so the district is compared.
- `wrong_district`: rows copied from another district's workbook. Not linked.
- `wrong_office`: sarpanch winners stored as mukhiya. Not linked.
- `open`: linked, with a doubt that the source page would settle.

## Exceptions

Add a row when a document or a reading settles a pair the names cannot. `left_key` and
`right_key` are the keys the link uses (for `2016_2021`, the 2021 `unit_id` and the 2016
`district_block_unit` codes). Give the document and page. The build stops if a listed
name has changed, because the decision was about that name. Pairs waiting for a reader
are in [mukhiya_links_to_review.csv](../../checks/mukhiya_links_to_review.csv).
