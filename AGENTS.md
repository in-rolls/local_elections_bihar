# Working on this data repository

This is a point-in-time data collection. Follow the [data-repository policy](https://github.com/soodoku/data-repos#maintenance-policy).

- Preserve sources, collection dates, provenance, schemas and reproducible parsing commands.
- A published winner/candidate record needs the person and enough geography to locate the office seat (for Mukhiya: district, block and GP), or a documented seat identifier. Inspect originals and companion sources to recover missing locations before dropping an extract. Label inferred links and preserve their evidence; a source-row serial alone is not a seat identifier.
- Run the affected parser tests once when code changes. Check schemas, keys, missingness and source/output hashes when data change. Review documentation edits directly.
- Keep full-data validation, reprocessing, scraping and publication explicit. Do not run them for routine edits or repeat successful checks without a relevant change or failure.
- Do not add blanket CI, recurring dependency checks, version matrices, Docker/VM checks, pre-commit, Preen or package-release scaffolding. These collections do not need continuous package maintenance.
- Use the existing environment and standard tools. Install missing dependencies only for the checks needed by the current change; do not provision a matrix of environments.
- Ask when source meaning or credentials are unclear. Check official documentation for API questions. Preserve unrelated work and never infer substantive data values to make a check pass.

## Year-first election catalog

Keep state sources, local office names and parsing here. Use the
[national definitions](https://github.com/in-rolls/local_elections/blob/b69ad6a1dbf544e07b9218cacbc6be50b1db4e31/docs/state_repositories.md)
for `body_type`, `tier` and `record_type` in `data/release/catalog.csv`.
Check the institution a local office belongs to before mapping its name.
Propose new codes and rejection tests in the national repository first.

Run `make year-first` with the national `src` on PYTHONPATH, PyArrow 23.0.1
and a fresh output directory. The Election catalog workflow runs the national
validator pinned in `.github/workflows/election-catalog.yml` on release changes.
Inspect changed source rows before updating checksums. A passing check
cannot establish that a valid office code was assigned to the right contest.

Final exports use `YYYY/<office>_<plural_record_type>.parquet`. Preserve
the source filenames. Include state, body_type, tier and record_type on
each row and year for dated tables. Review national drift warnings before
updating the validator and the definitions link together.
