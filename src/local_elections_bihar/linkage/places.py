"""Decide which place names in two sources name the same gram panchayat.

Candidates share a reviewed district and block. Filler and list serials come off.
Numbers and directions are compared exactly. What is left is scored letter by
letter with costs learned from official Hindi-English name pairs
(`letter_costs.json`), so a usual respelling (v/w, i/e, a dropped "a") costs
little and an unusual one costs a lot. Every matching letter adds evidence, so a
short name needs a closer match than a long one.

A pair links only if each name is the other's best candidate by `MARGIN`. A
rejected pair never promotes the runner-up.
"""

import json
import re
import unicodedata
from dataclasses import dataclass
from functools import cache
from itertools import permutations
from pathlib import Path

import polars as pl
from preclink import MarginFilter

LETTERS = "abcdefghijklmnopqrstuvwxyz"
COSTS = Path(__file__).with_name("letter_costs.json")
# Natural-log odds: the best candidate is at least e = 2.7 times likelier than the
# next. Hiding councils gave the same share of wrong links at 0, 3 and 5.
MARGIN = 1.0
# Share of the best score the shorter name could reach. Above NAME_SHARE the name
# settles it; between 0 and NAME_SHARE a second fact must agree. Chosen on
# 2016-2021 by hiding councils from both lists and counting wrong links.
NAME_SHARE = 0.3
# Log odds of equal and unequal ward counts: 97% of same-council pairs agree and
# 19% of unrelated pairs in a block do.
WARDS_AGREE, WARDS_DIFFER = 1.6, -3.4
ONE_SIDED = -2.0
# One name has a word the other lacks (Madhopur, Madhopur Chaturi), or the same
# words in another order (Rajpur Chaura, Chaura Rajpur).
EXTRA_WORDS, REORDERED = -3.0, -1.0
# A direction one source glues to the name (Uttarserthu) is no longer one-sided
# when the names match this well with it left in.
WHOLE_SHARE = 0.8

CONSONANTS = dict(
    zip(
        "क ख ग घ ङ च छ ज झ ञ ट ठ ड ढ ण त थ द ध न प फ ब भ म य र ल व श ष स ह ळ".split(),
        "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v "
        "sh sh s h l".split(),
        strict=True,
    )
)
VOWELS = dict(
    zip(
        "अ आ इ ई उ ऊ ए ऐ ओ औ ऋ ऑ".split(),
        "a aa i ee u oo e ai o au ri o".split(),
        strict=True,
    )
)
VOWEL_SIGNS = dict(zip("ािीुूेैोौृॉ", "aa i ee u oo e ai o au ri o".split(), strict=True))
NASALS = "ंँ"
VIRAMA, NUKTA = "्", "़"
DEVANAGARI = re.compile("[\u0900-\u097f]")
DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
ROMAN = {
    n: i for i, n in enumerate("i ii iii iv v vi vii viii ix x xi xii".split(), start=1)
}
ROMAN_END = re.compile(r"^(.*[a-z].*?)[\s\-.(]+([ivx]+)\s*\)?\s*$")
# A closing पं0 is "panchayat"; an opening one is "west".
FILLER = re.compile(
    r"(?:ग्राम\s*)?पंचायत|(?<=\s)पं[0.]*$|\bgram\s+panchayat\b|\bg\.?\s?p\.?(?!\w)"
)
# Typing habits of the sources: ॉ and ॅ for the nasal ाँ, ङ for ड़, and the dotted
# circle a font prints for a vowel sign without a letter.
TYPED = (("ॉ", "ाँ"), ("ऑ", "आँ"), ("ॅ", "ँ"), ("ङ", "ड़"), ("◌", ""))
LEADING_SERIAL = re.compile(r"^\s*\d+\s*[-.)]*\s*")
# In a numbered list, also a serial with a stray syllable before it: "लढ29 चौकीहसन".
LISTED_SERIAL = re.compile(r"^\s*[^\d\s]{0,3}0*[1-9]\d*\s*[-.)]*\s*")


def clean(name, *, listed=False):
    """Printed name in lower case with ASCII digits and without filler.
    `listed` says the source prints a list serial before each name."""
    text = unicodedata.normalize("NFC", name or "").translate(DIGITS).lower()
    text = re.sub("[\u200c\u200d]", "", text)
    for typed, meant in TYPED:
        text = text.replace(typed, meant)
    # Font conversion prints ि before the letter it follows ("पशि् च मी",
    # "पश् िचम") and leaves a gap inside conjuncts ("गम् भीरपुर").
    text = re.sub(rf"ि{VIRAMA}\s*([क-ह])|{VIRAMA}\s*ि\s*([क-ह])", _reorder, text)
    text = re.sub(VIRAMA + r"\s+(?=[\u0915-\u0939])", VIRAMA, text)
    if listed:
        text = LISTED_SERIAL.sub("", text)
    return re.sub(r"\s+", " ", FILLER.sub(" ", text)).strip()


def _reorder(match):
    return f"{VIRAMA}{match[1] or match[2]}ि"


def prints_serials(names):
    """Whether a list numbers its entries. A lone leading number may be part of
    a name."""
    names = [n for n in names if n]
    numbered = sum(bool(LEADING_SERIAL.match(n.translate(DIGITS))) for n in names)
    return len(names) >= 5 and numbered >= 0.8 * len(names)


def roman_sections(names):
    """Names whose ending is a Roman numeral, read as its number. Two or more
    letters after a hyphen ("Govindpur-II") are always one. Otherwise the block
    must have the same name with another number, or with none: a lone "V" may be
    an initial."""
    found = {}
    for name in names:
        if match := ROMAN_END.match(name):
            if match[2] in ROMAN:
                found[name] = (match[1].strip(), ROMAN[match[2]])
    bases = {}
    for name in names:
        base, number = found.get(name, (name, 0))
        if name not in found and (
            digits := re.match(r"^(.*?)[\s\-.(]*(\d+)\)?$", name)
        ):
            base, number = digits[1].strip(), int(digits[2])
        bases.setdefault(base, set()).add(number)
    return {
        n: v
        for n, v in found.items()
        if bases[v[0]] - {v[1]} or re.search(r"-\s*[ivx]{2,}\s*$", n)
    }


def numbers(text):
    """Numbers in the order printed. A 0 marks an abbreviation (उ0)."""
    return tuple(int(n) for n in re.findall(r"\d+", text) if int(n))


def romanize(text):
    """Devanagari to Latin by a fixed letter table, without the final vowel."""
    text = unicodedata.normalize("NFD", text)
    out = []
    for i, c in enumerate(text):
        rest = text[i + 1 :].lstrip(NUKTA)[:1]
        if c in CONSONANTS:
            flap = text[i + 1 : i + 2] == NUKTA
            out.append(
                {"ड": "r", "ढ": "rh"}.get(c, CONSONANTS[c]) if flap else CONSONANTS[c]
            )
            if rest and (rest in CONSONANTS or rest in VOWELS or rest in NASALS):
                out.append("a")
        elif c in VOWELS:
            out.append(VOWELS[c])
        elif c in VOWEL_SIGNS:
            out.append(VOWEL_SIGNS[c])
        elif c in NASALS:
            out.append("m" if rest and rest in "पफबभम" else "n")
        elif c.isascii():
            out.append(c)
    return "".join(out)


def letters(text):
    """Lower-case letters a-z, without the glide some spellings write between
    vowels (Baruwa, Barua)."""
    text = romanize(text) if DEVANAGARI.search(text) else text
    return re.sub(r"(?<=[iu])[yw](?=[aeiou])", "", re.sub("[^a-z]", "", text))


@cache
def costs(script):
    """Letter-pair scores and the two scores for an unmatched letter."""
    table = json.loads(COSTS.read_text())[script]
    return table["pair"], table["left_only"], table["right_only"]


def align(a, b, tables):
    """Best total score over ways to line up two letter strings in order."""
    pair, left_only, right_only = tables
    row = [0.0]
    for y in b:
        row.append(row[-1] + right_only[y])
    for x in a:
        scores, skip = pair[x], left_only[x]
        new = [row[0] + skip]
        for j, y in enumerate(b):
            new.append(
                max(row[j] + scores[y], row[j + 1] + skip, new[j] + right_only[y])
            )
        row = new
    return row[-1]


def name_score(a, b, script):
    """Log odds that two letter strings spell one name, and that score as a share
    of the best the less informative of the two could reach."""
    if not a or not b:
        return 0.0, 0.0
    tables = costs(script)
    pair, left_only, _ = tables
    best_a = sum(max(*pair[x].values(), left_only[x]) for x in a)
    best_b = sum(max(pair[x][y] for x in LETTERS) for y in b)
    score = align(a, b, tables)
    return score, score / max(1.0, min(best_a, best_b))


def shorter(words):
    """The name less its first or last words, if enough of a name remains."""
    parts = [words[i:] for i in range(1, len(words))]
    parts += [words[:i] for i in range(1, len(words))]
    return [p for p in ("".join(p) for p in parts) if len(p) >= 4]


def words_score(a, b, script):
    """`name_score` on two tuples of words, allowing another word order or words
    only one source prints. Returns whether such extra words were set aside."""
    score, share = name_score("".join(a), "".join(b), script)
    best = (score, share, False)
    if share >= 2 * NAME_SHARE or len(a) + len(b) < 3:
        return best
    options = []
    if len(a) == len(b) <= 3:
        options += [
            (*name_score("".join(order), "".join(b), script), REORDERED, False)
            for order in permutations(a)
        ]
    options += [
        (*name_score(part, "".join(b), script), EXTRA_WORDS, True)
        for part in shorter(a)
    ]
    options += [
        (*name_score("".join(a), part, script), EXTRA_WORDS, True)
        for part in shorter(b)
    ]
    # A weak match on part of a name says nothing.
    options = [(s + c, h, e) for s, h, c, e in options if h >= 2 * NAME_SHARE]
    return max([best, *options])


@dataclass(frozen=True, slots=True)
class Name:
    """A printed name split into what is compared exactly and what is scored.
    `words` leaves the direction out and `whole` keeps it."""

    words: tuple
    whole: str
    numbers: tuple
    qualifiers: frozenset
    wards: int | None = None


def score_pairs(candidates, left, right, script, conflict):
    """Score candidate pairs of `Name`s. Pairs with conflicting numbers or
    qualifiers are left out: they are different places however alike the rest."""
    rows = []
    for a, b in candidates:
        x, y = left[a], right[b]
        if (x.numbers and y.numbers and x.numbers != y.numbers) or conflict(
            x.qualifiers, y.qualifiers
        ):
            continue
        score, share, extra = words_score(x.words, y.words, script)
        one_sided = bool(x.numbers) != bool(y.numbers)
        if x.qualifiers != y.qualifiers:
            whole = name_score(x.whole, y.whole, script)
            if whole[1] >= WHOLE_SHARE:
                score, share, extra = *whole, False
            else:
                one_sided = True
        wards = None if x.wards is None or y.wards is None else x.wards == y.wards
        evidence = {None: 0.0, True: WARDS_AGREE, False: WARDS_DIFFER}[wards]
        total = score + evidence + ONE_SIDED * one_sided
        rows.append((a, b, score, share, one_sided, extra, wards, total))
    return pl.DataFrame(
        rows,
        schema={
            "left": pl.String,
            "right": pl.String,
            "name_log_odds": pl.Float64,
            "name_share": pl.Float64,
            "one_sided": pl.Boolean,
            "extra_words": pl.Boolean,
            "wards_agree": pl.Boolean,
            "score": pl.Float64,
        },
        orient="row",
    )


def decide(pairs):
    """Mutual clear winners, and the pairs a reviewer should read.

    `linked` rests on the name, or on the name and ward count. `review` gives a
    reason: a direction, number or word only one name states, a weak name with no
    second fact, or a rival too close to rule out."""
    contest = pairs.select(
        pl.col("left").alias("left_index"),
        pl.col("right").alias("right_index"),
        "score",
    ).to_pandas()
    won = MarginFilter(MARGIN, reciprocal=True).filter(contest).index.to_list()
    strong = pl.col("name_share") >= NAME_SHARE
    plain = ~pl.col("one_sided") & ~pl.col("extra_words")
    by_wards = pl.col("wards_agree").fill_null(False)
    winners = pairs[won].filter(pl.col("name_share") > 0)
    winners = winners.with_columns(
        link_basis=pl.when(strong & plain)
        .then(pl.lit("name"))
        .when(by_wards)
        .then(pl.lit("name_and_wards")),
    ).with_columns(
        review_reason=pl.when(pl.col("link_basis").is_not_null())
        .then(None)
        .when(pl.col("one_sided"))
        .then(pl.lit("one_sided_qualifier"))
        .when(pl.col("extra_words"))
        .then(pl.lit("extra_words"))
        .otherwise(pl.lit("weak_name")),
    )
    rivals = (
        pairs.filter(strong & plain)
        .join(winners, on="left", how="anti")
        .join(winners, on="right", how="anti")
        .filter(pl.col("score") > pl.col("score").max().over("left") - MARGIN)
        .filter(pl.col("score") > pl.col("score").max().over("right") - MARGIN)
        .with_columns(
            link_basis=pl.lit(None, pl.String), review_reason=pl.lit("close_rival")
        )
    )
    return pl.concat([winners, rivals])
