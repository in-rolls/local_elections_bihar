"""Two checks on the Mukhiya links that share nothing with how they are published.

`blocks` counts, for every block heading, how many of its council names occur in each
2016 block of the district, and lists headings whose reviewed block is not the one
with the most. `hide` removes councils from both sides of 2016-2021 at random, links
what is left by name alone, and counts links that differ from the full ones.

    python -m local_elections_bihar.check.mukhiya_links blocks
    python -m local_elections_bihar.check.mukhiya_links hide
"""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import polars as pl

from local_elections_bihar.linkage import mukhiya, places

CLOSE = 0.6


def rows_by_source():
    """(district code, heading, printed name) for each source that the crosswalk
    covers."""
    sharan = pl.read_parquet(mukhiya.INPUTS["sharan_2006"])
    codes = mukhiya.DISTRICT_CODES_SHARAN
    hindi = {h: codes[e] for e, h in mukhiya.DISTRICTS_SHARAN.items()}
    y2011 = pl.read_parquet(mukhiya.INPUTS["winners_2011"])
    y2021 = mukhiya.gps_2021(mukhiya.transliterations())
    return {
        "2006 research roster": [
            (codes[d], b, n)
            for d, b, n in sharan.select(
                "district", "block", "gram_panchayat"
            ).iter_rows()
        ],
        "2006 SEC return": [
            (hindi[d], b or "", n)
            for d, b, n in mukhiya.gps_2006()
            .select("district", "block", "gram_panchayat")
            .iter_rows()
        ],
        "2011 district report": [
            (mukhiya.DISTRICTS_2011[d], b, n)
            for d, b, n in y2011.select(
                "district_raw", "block_raw", "panchayat_raw"
            ).iter_rows()
        ],
        "2021 SEC portal": [
            (d, f"{c} {b.strip()}", n)
            for d, c, b, n in y2021.select(
                "district_code", "block_code", "block", "name"
            ).iter_rows()
        ],
    }


def spellings(rows):
    """Distinct letter strings under each heading, by script."""
    names = mukhiya.read_names(
        [(i, (d, heading), name, None) for i, (d, heading, name) in enumerate(rows)]
    )
    out = defaultdict(set)
    for i, (district, heading, _) in enumerate(rows):
        if letters := "".join(names[i].words):
            out[district, heading].add(letters)
    return out


def check_source(source):
    seats = mukhiya.gps_2016()
    columns = seats.select("district_code", "block_code", "name")
    blocks = defaultdict(dict)
    for (district, block), names in spellings(list(columns.iter_rows())).items():
        blocks[district][block] = names
    rows = rows_by_source()[source]
    script = "english_english" if "roster" in source else "hindi_english"
    reviewed = mukhiya.block_crosswalk(source)
    agree, differ = 0, []
    for (district, heading), names in sorted(spellings(rows).items()):
        listed, relation = reviewed[district, heading]
        if not listed:
            continue
        found = Counter(
            {
                block: sum(
                    any(places.name_score(a, b, script)[1] >= CLOSE for b in known)
                    for a in names
                )
                for block, known in blocks[district].items()
            }
        )
        best, most = found.most_common(1)[0]
        if best in listed:
            agree += 1
        else:
            reviewed_count = sum(found[b] for b in listed)
            differ.append(
                f"  {district} {heading} ({relation}): reviewed "
                f"{sorted(listed)} has {reviewed_count} of {len(names)} names, "
                f"{best} has {most}"
            )
    summary = f"{source}: {agree} headings agree, {len(differ)} do not"
    return "\n".join([summary, *differ])


def check_blocks():
    with ProcessPoolExecutor(4) as pool:
        print(*pool.map(check_source, rows_by_source()), sep="\n")


def hide(shares=(0.1, 0.5), draws=3):
    _, right = mukhiya.source_2016()
    left = mukhiya.source_2021(mukhiya.gps_2021(mukhiya.transliterations()))
    published = pl.read_parquet(mukhiya.OUT / "mukhiya_2016_2021.parquet")
    full = set(
        published.select(
            "unit_id_2021",
            pl.concat_str("district_code", "block_code", "unit_code", separator="_"),
        ).iter_rows()
    )
    pairs = places.score_pairs(
        mukhiya.candidates(left, right),
        left.names,
        right.names,
        "hindi_english",
        mukhiya.qualifiers_conflict,
    ).with_columns(
        wards_agree=pl.lit(None, pl.Boolean),
        score=pl.col("name_log_odds") + places.ONE_SIDED * pl.col("one_sided"),
    )
    for share in shares:
        wrong = right_links = possible = 0
        for seed in range(draws):
            kept = [
                pairs[side]
                .unique()
                .sort()
                .sample(fraction=1 - share, seed=seed + extra)
                for side, extra in (("left", 0), ("right", 50))
            ]
            found = places.decide(
                pairs.filter(
                    pl.col("left").is_in(kept[0].implode())
                    & pl.col("right").is_in(kept[1].implode())
                )
            ).filter(pl.col("link_basis").is_not_null())
            links = set(found.select("left", "right").iter_rows())
            lefts, rights = set(kept[0]), set(kept[1])
            possible += sum(a in lefts and b in rights for a, b in full)
            right_links += len(links & full)
            wrong += len(links - full)
        print(
            f"{share:.0%} hidden on each side: {wrong} of {wrong + right_links} links "
            f"differ ({wrong / (wrong + right_links):.2%}), "
            f"{right_links / possible:.1%} of possible links found"
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=["blocks", "hide"])
    {"blocks": check_blocks, "hide": hide}[parser.parse_args().check]()


if __name__ == "__main__":
    main()
