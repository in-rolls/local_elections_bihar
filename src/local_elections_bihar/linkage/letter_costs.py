"""Learn what respelling a Hindi place name in English usually changes.

Reads the Local Government Directory's gram panchayat names, which print each
name in both scripts, for Hindi-speaking states other than Bihar. Lines up the
letters of each pair, counts which Hindi letter meets which English one, and
repeats with the counts as the new scores. A score is the log of how much more
often two letters meet in one name than they would by chance.

    python -m local_elections_bihar.linkage.letter_costs lgd_gram_panchayats.parquet
"""

import argparse
import hashlib
import json
import math
import random
import re
from collections import Counter
from pathlib import Path

import polars as pl
from rapidfuzz.distance import Levenshtein

from local_elections_bihar.linkage.places import (
    COSTS,
    DEVANAGARI,
    LETTERS,
    clean,
    letters,
)

STATES = [
    "Chhattisgarh",
    "Haryana",
    "Himachal Pradesh",
    "Jharkhand",
    "Madhya Pradesh",
    "Rajasthan",
    "Uttar Pradesh",
    "Uttarakhand",
]
SAMPLE, ROUNDS, GAP = 12_000, 4, "-"


def name_pairs(path):
    table = pl.read_parquet(path).filter(pl.col("state_name").is_in(STATES))
    pairs = [
        (letters(clean(hindi)), letters(clean(english)))
        for english, hindi in table.select("gp_name", "gp_name_local")
        .drop_nulls()
        .iter_rows()
        if DEVANAGARI.search(hindi) and not re.search(r"[\d(]", english + hindi)
    ]
    sample = random.Random(0).sample(pairs, SAMPLE)
    # A directory entry may carry a different name in each script.
    return [p for p in sample if all(p) and Levenshtein.normalized_similarity(*p) > 0.5]


def count_alignment(a, b, tables, counts):
    pair, left_only, right_only = tables
    grid = [[0.0] * (len(b) + 1) for _ in range(len(a) + 1)]
    step = [[GAP] * (len(b) + 1) for _ in range(len(a) + 1)]
    for i in range(len(a) + 1):
        for j in range(len(b) + 1):
            options = []
            if i and j:
                options.append((grid[i - 1][j - 1] + pair[a[i - 1]][b[j - 1]], "both"))
            if i:
                options.append((grid[i - 1][j] + left_only[a[i - 1]], "left"))
            if j:
                options.append((grid[i][j - 1] + right_only[b[j - 1]], "right"))
            if options:
                grid[i][j], step[i][j] = max(options)
    i, j = len(a), len(b)
    while i or j:
        move = step[i][j]
        x = a[i - 1] if move in ("both", "left") else GAP
        y = b[j - 1] if move in ("both", "right") else GAP
        counts[x, y] += 1
        i -= x != GAP
        j -= y != GAP


def scores(joint):
    """Log odds against chance from letter-pair probabilities with gaps."""
    left = {x: sum(joint[x, y] for y in LETTERS + GAP) for x in LETTERS}
    right = {y: sum(joint[x, y] for x in LETTERS + GAP) for y in LETTERS}
    return (
        {
            x: {y: math.log(joint[x, y] / (left[x] * right[y])) for y in LETTERS}
            for x in LETTERS
        },
        {x: math.log(joint[x, GAP] / left[x]) for x in LETTERS},
        {y: math.log(joint[GAP, y] / right[y]) for y in LETTERS},
    )


def smoothed(counts):
    joint = {
        (x, y): counts[x, y] + (0.3 if GAP in (x, y) else 0.05)
        for x in LETTERS + GAP
        for y in LETTERS + GAP
        if (x, y) != (GAP, GAP)
    }
    total = sum(joint.values())
    return {k: v / total for k, v in joint.items()}


def english_english(joint):
    """Two English spellings of one Hindi name differ by what each does with
    the same Hindi letter, so sum over that letter."""
    out = Counter()
    for h in LETTERS:
        share = sum(joint[h, y] for y in LETTERS + GAP)
        for x in LETTERS + GAP:
            for y in LETTERS + GAP:
                out[x, y] += joint[h, x] * joint[h, y] / share
    for y in LETTERS:
        out[GAP, y] += joint[GAP, y]
        out[y, GAP] += joint[GAP, y]
    return out


def learn(pairs):
    tables = (
        {x: {y: 3.0 if x == y else -4.0 for y in LETTERS} for x in LETTERS},
        dict.fromkeys(LETTERS, -3.0),
        dict.fromkeys(LETTERS, -3.0),
    )
    for _ in range(ROUNDS):
        counts = Counter()
        for a, b in pairs:
            count_alignment(a, b, tables, counts)
        joint = smoothed(counts)
        tables = scores(joint)
    return tables, scores(english_english(joint))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    path = parser.parse_args().directory
    pairs = name_pairs(path)
    names = ("pair", "left_only", "right_only")

    def rounded(tables):
        return json.loads(
            json.dumps(dict(zip(names, tables, strict=True))),
            parse_float=lambda s: round(float(s), 3),
        )

    hindi, english = learn(pairs)
    table = {
        "source": {
            "file": path.name,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "states": STATES,
            "name_pairs": len(pairs),
        },
        "hindi_english": rounded(hindi),
        "english_english": rounded(english),
    }
    COSTS.write_text(json.dumps(table, indent=1) + "\n")


if __name__ == "__main__":
    main()
