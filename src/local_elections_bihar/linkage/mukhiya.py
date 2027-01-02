"""Link Mukhiya seats across the 2006, 2011, 2016 and 2021 general elections.

No source carries a GP identifier that survives between elections: 2016 numbers
GPs within a block and prints romanized names, 2021 uses district-wide panchayat
ids and Devanagari names, and the 2011 district reports print Devanagari GP names
under romanized block headings.

Each source's block headings map to 2016 blocks through a reviewed crosswalk, and
GPs are compared only inside them. `places` decides which names match. Ward counts
serve as the second fact where both sources have them. Reviewed exceptions come
first and override the names.

`gp_latin` columns romanize Devanagari names for display with indicate's local
model. They play no part in the link.
"""

import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from dataclasses import dataclass
from importlib.metadata import version
from pathlib import Path

import polars as pl

from local_elections_bihar.linkage import places
from local_elections_bihar.linkage.places import Name

DATA = Path("data")
OUT = DATA / "release" / "linkage"
TRANSLITERATIONS = OUT / "place_transliterations.parquet"
BLOCKS = DATA / "manual" / "crosswalks" / "blocks_to_2016.csv"
EXCEPTIONS = DATA / "manual" / "crosswalks" / "mukhiya_exceptions.csv"
REVIEW = DATA / "checks" / "mukhiya_links_to_review.csv"
INPUTS = {
    "seats_2016": DATA / "release/2016/seats.parquet",
    "seats_2021": DATA / "release/2021/seats.parquet",
    "reservations_2021": DATA / "release/2021/term_feed_reservations.parquet",
    "winners_2011": DATA / "release/2011/winners.parquet",
    "seats_2006": DATA / "release/2006/seats.parquet",
    "sharan_2006": DATA / "release/2006/reservations.parquet",
}
# Every district the 2011 reports cover, spelled as the reports print it.
DISTRICTS_2011 = {
    "Aurangabad": "35",
    "BEGUSARAI": "20",
    "BHAGALPUR": "22",
    "BHOJPUR": "29",
    "BUXAR": "30",
    "GAYA": "36",
    "GOPALGANJ": "15",
    "JAMUI": "38",
    "JEHANABAD": "34",
    "KAIMUR": "31",
    "KATIHAR": "10",
    "KHAGARIA": "21",
    "KISHANGANJ": "08",
    "Lakhisaray": "25",
    "MADHUBANI": "05",
    "NALANDA": "27",
    "PATNA": "28",
    "ROHTAS": "32",
    "SAHARSA": "12",
    "SAMASTIPUR": "19",
    "SARAN": "17",
    "SIWAN": "16",
    "W.CHAMPARAN": "01",
}
# Twin villages are distinguished by these; "Kalan" is not "Khurd". Sources glue
# them to the name ("Badwankala", "Tiyarakhurd") and shorten Kalan to Kala, Kla.
# Chakla is a word of its own.
# The Devanagari patterns avoid \b, which Python does not see after a vowel sign.
TWINS = {
    "kalan": r"\bkal[ae]?n\b|\bkalaan\b|(?<=[a-z]{3})(?<!cha)\s?k(?:al|l)a\s*$"
    r"|(?<=[a-z]{3}\s)kala\b"
    r"|(?:\s|(?<=[\u0900-\u097f]{2})(?<!च))कला[ंँ]?(?![\u0900-\u097f])|\sकाला\s*$",
    "khurd": r"kh(?:ur|ura|ru)dh?\b|ख[ुू]?र्द",
    "buzurg": r"\bbuzurg\b|\bbujurg\b|ब[ुू](?:ज़?[ुू]र्|र्ज[ुू]?)ग",
}
# Sharan's file names its districts in English; the 2006 workbooks in Hindi.
DISTRICTS_SHARAN = {
    "ARARIA": "अररिया",
    "ARWAL": "अरवल",
    "AURANGABAD": "औरंगाबाद",
    "BANKA": "बांका",
    "BEGUSARAI": "बेगुसराय",
    "BHAGALPUR": "भागलपुर",
    "BHOJPUR": "भोजपुर",
    "BUXAR": "बक्सर",
    "DARBHANGA": "दरभंगा",
    "GAYA": "गया",
    "GOPALGANJ": "गोपालगंज",
    "JAMUI": "जमुई",
    "JEHANABAD": "जहानाबाद",
    "KAIMUR (BHABUA)": "कैमूर",
    "KATIHAR": "कटिहार",
    "KHAGARIA": "खगडिया",
    "KISHANGANJ": "किशनगंज",
    "LAKHISARAI": "लखीसराय",
    "MADHEPURA": "मधेपुरा",
    "MADHUBANI": "मधुबनी",
    "MUNGER": "मुंगेर",
    "MUZAFFARPUR": "मुजफ्फरपुर",
    "NALANDA": "नालन्दा",
    "NAWADA": "नवादा",
    "PASHCHIM CHAMPARAN": "बेतिया",
    "PATNA": "पटना",
    "PURBI CHAMPARAN": "पूर्वी चम्पारण",
    "PURNIA": "पूर्णिया",
    "ROHTAS": "रोहतास",
    "SAHARSA": "सहरसा",
    "SAMASTIPUR": "समस्तीपुर",
    "SARAN": "सारण",
    "SHEIKHPURA": "शेखपुरा",
    "SHEOHAR": "शिवहर",
    "SITAMARHI": "सीतामढ़ी",
    "SIWAN": "सिवान",
    "SUPAUL": "सुपौल",
    "VAISHALI": "वैशाली",
}
# The same districts under the codes the 2016 form uses.
DISTRICT_CODES_SHARAN = {
    "ARARIA": "07",
    "ARWAL": "33",
    "AURANGABAD": "35",
    "BANKA": "23",
    "BEGUSARAI": "20",
    "BHAGALPUR": "22",
    "BHOJPUR": "29",
    "BUXAR": "30",
    "DARBHANGA": "13",
    "GAYA": "36",
    "GOPALGANJ": "15",
    "JAMUI": "38",
    "JEHANABAD": "34",
    "KAIMUR (BHABUA)": "31",
    "KATIHAR": "10",
    "KHAGARIA": "21",
    "KISHANGANJ": "08",
    "LAKHISARAI": "25",
    "MADHEPURA": "11",
    "MADHUBANI": "05",
    "MUNGER": "24",
    "MUZAFFARPUR": "14",
    "NALANDA": "27",
    "NAWADA": "37",
    "PASHCHIM CHAMPARAN": "01",
    "PATNA": "28",
    "PURBI CHAMPARAN": "02",
    "PURNIA": "09",
    "ROHTAS": "32",
    "SAHARSA": "12",
    "SAMASTIPUR": "19",
    "SARAN": "17",
    "SHEIKHPURA": "26",
    "SHEOHAR": "03",
    "SITAMARHI": "04",
    "SIWAN": "16",
    "SUPAUL": "06",
    "VAISHALI": "18",
}
# Sharan's file writes compass words in English ("ARER NORTH", "PAROO [N]",
# even "NORTHI" for उत्तरी) where the 2006 workbooks print the Hindi word or its
# abbreviation (उ0). Each side's word is read into the key and taken out of the
# name, so the rest of the name is compared like with like.
COMPASS_ENGLISH = {
    "east": r"\beast(?:i|ri)?\b|\bpoorav\b|[\[(]\s*e\s*[\])]|^e\.\s",
    "west": r"\bwest[i]?\b|[\[(]\s*w\s*[\])]|^w\.\s",
    "north": r"\bnorth[i]?\b|[\[(]\s*n\s*[\])]|^n\.\s",
    "south": r"\bsouth[i]?\b|[\[(]\s*s\s*[\])]|^s\.\s",
    "middle": r"\bmiddle\b|[\[(]\s*m\s*[\])]",
}
# Includes the misspellings the sources print: पुर्वी, पशिचमी, दक्षणी. Short ones
# must stand alone, since पुरवा (hamlet) ends many names.
COMPASS_HINDI = {
    "east": r"प[ुू]र्[वब]ी?|पूर[वब]ी?|(?<!\S)(?:पुर[वब]ी?|पूवीँ?|पर्वी|पु0)(?!\S)|पू0",
    "west": r"पं?श[ि्]*\s*[चव][ि्]*(?:\s*मी?(?!\S)|मी?)|^पं0(?=\s)|पच्छिमी?|प0",
    "north": r"उत्\s*तर[ीा]?|उतर(?![ैेथ])ी?|उ0",
    "south": r"दक्ष[िीं]*[णन]ी?|द[खछ]िन|द0",
    "middle": r"म[धघ]्य(?:वर्ती)?|(?<!\S)मद्य(?!\S)|म0\s*$",
}
COMPASS_WORD = re.compile("|".join(COMPASS_HINDI.values()))
# The spellings the 2016 form and the romanizations use: PASHICHMI, UTRI, DCHNI.
COMPASS_ROMANIZED = {
    "east": r"\bp[uo]+r(?:v[iay]?|wi?|a?[bv](?:i|ee)?)\b",
    "west": r"\bpa[sc][achi]{0,6}m(?:i|a?ee)?\b|\bpakshimi?\b|\bp0\b",
    "north": r"\but+[ae]?r(?:i|a|ee)?\b|(?<=\w\s)utta\s*$",
    "south": r"\bda?(?:ka)?s?[kc][chs]*[ai]?n(?:i|a|ee)?\b|\bdashin\b|\bdsakshin\b",
    "middle": r"\bmadh(?:ya|ay|y)(?:varti)?\b",
}
# Glued to the end of a longer name: ALAMNAGARSOUTH, Karhiyapurvi, Chatrauttar.
COMPASS_GLUED = {
    "east": r"(?<=[a-z]{4})(?:east|purvi)\b",
    "west": r"(?<=[a-z]{4})(?:west|pas?chimi?)\b",
    "north": r"(?<=[a-z]{4})(?:north|uttari?)\b",
    "south": r"(?<=[a-z]{4})(?:south|dakshini?)\b",
    "middle": r"(?<=[a-z]{4})madhya\b",
}
# Every way a source writes each direction. A source mixes them: the 2016 form
# prints "Parsauni south" beside "Parsauni Dakshini".
COMPASS = {
    d: "|".join(
        (COMPASS_ENGLISH[d], COMPASS_HINDI[d], COMPASS_ROMANIZED[d], COMPASS_GLUED[d])
    )
    for d in COMPASS_ENGLISH
}
CODE_PREFIX = re.compile(r"^\s*\d+\s*-\s*")


# A name may state a direction, a twin-village qualifier, both or neither. Two
# names conflict only when both state one from the same family and they differ.
QUALIFIER_FAMILIES = (
    frozenset({"east", "west", "north", "south", "middle"}),
    frozenset({"kalan", "khurd", "buzurg", "khas"}),
)


def qualifiers_conflict(a, b):
    return any((a & f) and (b & f) and (a & f) != (b & f) for f in QUALIFIER_FAMILIES)


def compass(text):
    return frozenset(d for d, p in COMPASS.items() if re.search(p, text))


def twins(text):
    return frozenset(d for d, p in TWINS.items() if re.search(p, text))


def without_compass(text):
    """The name less its direction, unless the direction is the name: Uttra,
    Dakhin Gaon (gaon is "village")."""
    rest = text
    for pattern in COMPASS.values():
        rest = re.sub(pattern, " ", rest)
    village = places.letters(rest)
    return text if village in ("", "gaon", "gaav", "gaanv", "gaamv") else rest


@dataclass(frozen=True, slots=True)
class Source:
    """One source's GPs: printed names, and the 2016 blocks each may fall in."""

    names: dict
    printed: dict
    district: dict
    blocks: dict


def block_crosswalk(source):
    """Block heading to its 2016 blocks and how they relate."""
    found = {}
    table = pl.read_csv(BLOCKS, infer_schema=False).filter(pl.col("source") == source)
    for r in table.iter_rows(named=True):
        key = (r["district_code"], r["block_heading"] or "")
        codes, _ = found.setdefault(key, (set(), r["relation"]))
        if r["block_code_2016"]:
            codes.add(r["block_code_2016"])
    return found


def read_names(rows):
    """`Name` for each (key, heading, printed name, wards). Serials and Roman
    numerals are judged on all the names under one heading."""
    listed = defaultdict(list)
    for _, heading, name, _ in rows:
        listed[heading].append(CODE_PREFIX.sub("", name or ""))
    cleaned, sections = {}, {}
    for heading, names in listed.items():
        serials = places.prints_serials(names)
        cleaned[heading] = {n: places.clean(n, listed=serials) for n in names}
        sections[heading] = places.roman_sections(list(cleaned[heading].values()))
    out = {}
    for key, heading, name, wards in rows:
        text = cleaned[heading][CODE_PREFIX.sub("", name or "")]
        roman = ()
        if text in sections[heading]:
            text, number = sections[heading][text]
            roman = (number,)
        rest = without_compass(text)
        words = tuple(w for w in map(places.letters, rest.split()) if w)
        out[key] = Name(
            words=words,
            whole=places.letters(text),
            numbers=roman or places.numbers(rest),
            qualifiers=compass(text) | twins(text),
            wards=wards,
        )
    return out


def source(rows, crosswalk=None):
    """A `Source` from (key, district code, heading, printed name, wards). Without
    a crosswalk the heading is already a 2016 block code."""
    kept, blocks = [], {}
    for key, district, heading, name, wards in rows:
        codes, relation = (
            ({heading}, "same")
            if crosswalk is None
            else crosswalk[district, heading or ""]
        )
        if relation in ("wrong_district", "wrong_office"):
            continue
        # None: the source does not separate the district's blocks.
        blocks[key] = None if relation == "whole_district" else codes
        kept.append((key, (district, heading), name, wards))
    return Source(
        names=read_names(kept),
        printed={key: name for key, _, name, _ in kept},
        district={key: heading[0] for key, heading, _, _ in kept},
        blocks=blocks,
    )


def candidates(left, right):
    """Pairs whose reviewed 2016 blocks overlap."""
    by_district = defaultdict(list)
    for key, district in right.district.items():
        by_district[district].append((key, right.blocks[key]))
    return [
        (a, b)
        for a, district in left.district.items()
        for b, blocks in by_district[district]
        if left.blocks[a] is None or blocks is None or left.blocks[a] & blocks
    ]


def exceptions(link, left, right):
    """Reviewed decisions for one link. Stops if a listed name has changed, since
    the decision was about that name."""
    decided = {"same": [], "different": []}
    with EXCEPTIONS.open(newline="", encoding="utf-8") as file:
        for r in csv.DictReader(file):
            if r["link"] != link:
                continue
            for side, place in ((left, "left"), (right, "right")):
                if side.printed.get(r[f"{place}_key"]) != r[f"{place}_name"]:
                    raise ValueError(f"Reviewed exception no longer matches: {r}")
            decided[r["decision"]].append((r["left_key"], r["right_key"]))
    return decided["same"], set(decided["different"])


def link(name, left, right, script="hindi_english"):
    """Linked pairs and pairs to review."""
    same, different = exceptions(name, left, right)
    taken = {a for a, _ in same}, {b for _, b in same}
    pairs = [
        (a, b)
        for a, b in candidates(left, right)
        if a not in taken[0] and b not in taken[1] and (a, b) not in different
    ]
    found = places.decide(
        places.score_pairs(pairs, left.names, right.names, script, qualifiers_conflict)
    )
    reviewed = pl.DataFrame(same, schema=["left", "right"], orient="row").select(
        pl.col("left", "right").cast(pl.String), link_basis=pl.lit("reviewed")
    )
    linked = pl.concat(
        [found.filter(pl.col("link_basis").is_not_null()), reviewed], how="diagonal"
    ).select("left", "right", "name_log_odds", "name_share", "link_basis")
    review = found.filter(pl.col("review_reason").is_not_null()).select(
        pl.lit(name).alias("link"),
        pl.col("left").alias("left_key"),
        pl.col("left").replace_strict(left.printed).alias("left_name"),
        pl.col("right").alias("right_key"),
        pl.col("right").replace_strict(right.printed).alias("right_name"),
        "name_log_odds",
        "name_share",
        "review_reason",
    )
    return rounded(linked), rounded(review).sort("left_key", "right_key")


def rounded(table):
    return table.with_columns(pl.col("name_log_odds", "name_share").round(3))


def transliterations(path=TRANSLITERATIONS):
    return dict(pl.read_parquet(path).select("native", "latin").iter_rows())


def generator(path=TRANSLITERATIONS):
    return json.loads(path.with_suffix(".json").read_text())["generator"]


def transliteration_method(path=TRANSLITERATIONS):
    """What produced the romanizations, e.g. "indicate 0.10.0 model" (NAMING.md
    asks every *_latin value to say how it was made)."""
    info = generator(path)
    return f"indicate {info['indicate']} {info['engine']}"


def method_beside(column):
    return (
        pl.when(pl.col(column).is_not_null())
        .then(pl.lit(transliteration_method()))
        .alias(column.replace("gp_latin", "gp_latin_method"))
    )


def gps_2016():
    """2016 Mukhiya seats. Seats whose form code names two places (Siwan,
    Ziradei 10) cannot be tied to one results page and are left unlinked."""
    seats = pl.read_parquet(INPUTS["seats_2016"]).filter(~pl.col("code_repeated"))
    wards = (
        seats.filter(pl.col("office") == "ward_member")
        .group_by("district_code", "block_code", "panchayat_code")
        .agg(wards=pl.len())
        .rename({"panchayat_code": "unit_code"})
    )
    return (
        seats.filter(pl.col("office") == "mukhiya")
        .join(wards, on=["district_code", "block_code", "unit_code"], how="left")
        .with_columns(
            key=pl.concat_str(
                "district_code", "block_code", "unit_code", separator="_"
            ),
            name=pl.col("unit").str.replace(CODE_PREFIX.pattern, ""),
        )
    )


def gps_2021(translit):
    seats = pl.read_parquet(INPUTS["seats_2021"])
    wards = (
        seats.filter(pl.col("post_id") == 1)
        .group_by("district_id", "block_id", "panchayat_id")
        .agg(wards=pl.len())
    )
    return (
        pl.read_parquet(INPUTS["reservations_2021"])
        .filter(pl.col("post_id") == 3)
        .join(wards, on=["district_id", "block_id", "panchayat_id"], how="left")
        .with_columns(
            key=pl.col("unit_id"),
            district_code=pl.col("district_id").cast(pl.String).str.zfill(2),
            block_code=pl.col("block_id").cast(pl.String).str.zfill(3),
            name=pl.col("panchayat"),
            latin=pl.col("panchayat").replace_strict(translit, default=None),
        )
    )


def source_2016():
    g16 = gps_2016()
    columns = g16.select("key", "district_code", "block_code", "name", "wards")
    return g16, source(columns.iter_rows())


def source_2021(g21):
    return source(
        g21.select(
            "key",
            "district_code",
            pl.concat_str(
                "block_code", pl.col("block").str.strip_chars(), separator=" "
            ),
            "name",
            "wards",
        ).iter_rows(),
        block_crosswalk("2021 SEC portal"),
    )


def link_2016_2021(translit):
    g21 = gps_2021(translit)
    g16, right = source_2016()
    left = source_2021(g21)
    pairs, review = link("2016_2021", left, right)
    out = (
        pairs.rename({"left": "unit_id_2021", "right": "key_2016"})
        .join(
            g16.select(
                pl.col("key").alias("key_2016"),
                "district_code",
                "block_code",
                "unit_code",
                pl.col("name").alias("gp_2016"),
                pl.col("wards").alias("wards_2016"),
            ),
            on="key_2016",
        )
        .join(
            g21.select(
                pl.col("key").alias("unit_id_2021"),
                "panchayat_id",
                pl.col("name").alias("gp_2021"),
                pl.col("latin").alias("gp_latin_2021"),
                pl.col("wards").alias("wards_2021"),
                pl.col("reserved_raw").alias("reserved_2021"),
            ),
            on="unit_id_2021",
        )
        .join(
            g16.select(
                pl.col("key").alias("key_2016"),
                pl.col("reserved_raw").alias("reserved_2016"),
            ),
            on="key_2016",
        )
        .sort("district_code", "block_code", "unit_code")
    )
    by_name = out.filter(pl.col("link_basis") == "name")
    both = out.filter(pl.col("reserved_2016").is_not_null()).with_columns(
        reservation("reserved_2016"), reservation("reserved_2021")
    )
    held, held_chance = agreement(both, "reserved_2016", "reserved_2021")
    wards, wards_chance = agreement(by_name, "wards_2016", "wards_2021")
    checks = {
        "gps_2016": g16.height,
        "gps_2021": g21.height,
        "linked": out.height,
        **bases(out),
        "to_review": review.height,
        "ward_count_agreement_name_links": wards,
        "ward_count_agreement_random_pairing": wards_chance,
        "with_reservation": both.height,
        "reservation_agreement": held,
        "reservation_agreement_random_pairing": held_chance,
    }
    columns = (
        "district_code",
        "block_code",
        "unit_code",
        "unit_id_2021",
        "panchayat_id",
        "gp_2016",
        "gp_2021",
        "gp_latin_2021",
        method_beside("gp_latin_2021"),
        "wards_2016",
        "wards_2021",
        "name_log_odds",
        "name_share",
        "link_basis",
    )
    return out.select(columns), review, checks


def reservation(column):
    """Printed reservation as caste and woman, which 2016 and 2021 space and
    hyphenate differently ("अनारक्षित(महिला)", "अनारक्षित  (महिला)")."""
    return (
        pl.col(column)
        .str.replace_all("(अन्य)", "", literal=True)
        .str.replace_all(r"[\s-]", "")
        .alias(column)
    )


def bases(table):
    counts = table["link_basis"].value_counts(sort=True)
    return {f"linked_by_{b}": n for b, n in counts.iter_rows()}


def link_2011_2016(translit):
    g16, right = source_2016()
    w11 = (
        pl.read_parquet(INPUTS["winners_2011"])
        .filter(~pl.col("seat_label_repeated"))
        .with_columns(
            district_2011=pl.col("district_raw").replace_strict(DISTRICTS_2011),
            latin=pl.col("panchayat_raw").replace_strict(translit, default=None),
        )
    )
    left = source(
        w11.select(
            "record_id",
            "district_2011",
            "block_raw",
            "panchayat_raw",
            wards=pl.lit(None, pl.Int64),
        ).iter_rows(),
        block_crosswalk("2011 district report"),
    )
    pairs, review = link("2011_2016", left, right)
    out = (
        pairs.rename({"left": "record_id_2011", "right": "key_2016"})
        .join(
            w11.select(
                pl.col("record_id").alias("record_id_2011"),
                pl.col("block_raw").alias("block_2011"),
                pl.col("panchayat_raw").alias("gp_2011"),
                pl.col("latin").alias("gp_latin_2011"),
            ),
            on="record_id_2011",
        )
        .join(
            g16.select(
                pl.col("key").alias("key_2016"),
                "district_code",
                "block_code",
                "unit_code",
                pl.col("name").alias("gp_2016"),
            ),
            on="key_2016",
        )
        .select(
            "record_id_2011",
            "district_code",
            "block_code",
            "unit_code",
            "block_2011",
            "gp_2011",
            "gp_latin_2011",
            method_beside("gp_latin_2011"),
            "gp_2016",
            "name_log_odds",
            "name_share",
            "link_basis",
        )
        .sort("district_code", "block_code", "unit_code")
    )
    checks = {
        "records_2011": pl.read_parquet(INPUTS["winners_2011"]).height,
        "records_2011_unrepeated_labels": w11.height,
        "linked": out.height,
        **bases(out),
        "to_review": review.height,
    }
    return out, review, checks


def gps_2006():
    """Gram panchayats of the 2006 mukhiya seats, one row per printed
    (district, block, gram_panchayat): the workbooks repeat some and number
    seats only within a sheet, so the names are the only handle."""
    return (
        pl.read_parquet(INPUTS["seats_2006"])
        .filter(
            (pl.col("office") == "mukhiya") & pl.col("gram_panchayat").is_not_null()
        )
        .select("district", "block", "gram_panchayat")
        .unique(maintain_order=True)
        .with_row_index("key")
    )


def source_sharan(sharan):
    return source(
        (
            (str(ugp), DISTRICT_CODES_SHARAN[district], block, name, None)
            for ugp, district, block, name in sharan.select(
                "ugp", "district", "block", "gram_panchayat"
            ).iter_rows()
        ),
        block_crosswalk("2006 research roster"),
    )


def agreement(table, ours, theirs):
    """Share of rows where two columns agree, beside what pairing the same
    rows at random would give."""
    a = table.group_by(pl.col(ours).alias("v")).agg(a=pl.len())
    b = table.group_by(pl.col(theirs).alias("v")).agg(b=pl.len())
    chance = (
        a.join(b, on="v").select((pl.col("a") * pl.col("b")).sum()).item()
        / table.height**2
    )
    same = table.select((pl.col(ours) == pl.col(theirs)).mean()).item()
    return round(same, 4), round(chance, 4)


def link_2006_2016(links_2011):
    """Sharan's 2006 gram panchayats to the 2016 seats, which carry the codes
    the 2011 and 2021 links hang on. Both sides print names in Latin letters.

    The check is the 2011 reservation, which plays no part in the link: Bihar
    held a seat's reservation for two elections, so a 2006 gram panchayat
    should carry its 2011 label. `links_2011` supplies the 2011 record of a
    2016 seat."""
    sharan = pl.read_parquet(INPUTS["sharan_2006"])
    g16, right = source_2016()
    found, review = link("2006_2016", source_sharan(sharan), right, "english_english")
    pairs = found.with_columns(pl.col("left").cast(pl.Int32))
    out = (
        pairs.rename({"left": "ugp", "right": "key"})
        .join(
            g16.select(
                "key",
                "district_code",
                "block_code",
                "unit_code",
                pl.col("name").alias("gp_2016"),
            ),
            on="key",
        )
        .join(
            sharan.select(
                "ugp",
                pl.col("district").alias("district_sharan"),
                pl.col("block").alias("block_sharan"),
                pl.col("gram_panchayat").alias("gp_sharan"),
                "reserved_caste",
                "reserved_woman",
            ),
            on="ugp",
        )
        .sort("ugp")
    )
    printed = (
        out.join(
            links_2011.select(
                "record_id_2011", "district_code", "block_code", "unit_code"
            ),
            on=["district_code", "block_code", "unit_code"],
        )
        .join(
            pl.read_parquet(INPUTS["winners_2011"]).select(
                pl.col("record_id").alias("record_id_2011"),
                pl.col("reserved_woman").alias("woman_2011"),
                # 2011 prints the backward-class seats BC or EBC by district.
                pl.col("reserved_caste")
                .replace({"unreserved": "NONE", "BC": "EBC"})
                .alias("caste_2011"),
            ),
            on="record_id_2011",
        )
        .with_columns(pl.col("reserved_woman").cast(pl.Int64))
    )
    women = printed.filter(pl.col("woman_2011").is_not_null()).with_columns(
        pl.col("woman_2011").cast(pl.Int64)
    )
    caste = printed.filter(pl.col("caste_2011").is_not_null())
    woman_same, woman_chance = agreement(women, "reserved_woman", "woman_2011")
    caste_same, caste_chance = agreement(caste, "reserved_caste", "caste_2011")
    checks = {
        "gps_sharan": sharan.height,
        "gps_2016": g16.height,
        "linked": out.height,
        **bases(out),
        "to_review": review.height,
        "with_2011_woman_label": women.height,
        "woman_agreement_2006_2011": woman_same,
        "woman_agreement_random_pairing": woman_chance,
        "with_2011_caste_label": caste.height,
        "caste_agreement_2006_2011": caste_same,
        "caste_agreement_random_pairing": caste_chance,
    }
    return (
        out.select(
            "ugp",
            "district_code",
            "block_code",
            "unit_code",
            "district_sharan",
            "block_sharan",
            "gp_sharan",
            "gp_2016",
            "name_log_odds",
            "name_share",
            "link_basis",
        ),
        review,
        checks,
    )


def link_2006_sharan(translit):
    """Sharan's English-named gram panchayats to the 2006 mukhiya seats' own.

    The two sources divide some districts into different blocks (Sharan's
    Jainagar has 13 gram panchayats, the SEC's 15), so each is placed in 2016
    blocks by the reviewed crosswalk and compared where those overlap. Where the
    SEC workbook prints no blocks, the whole district is compared."""
    sharan = pl.read_parquet(INPUTS["sharan_2006"])
    seats = gps_2006()
    if set(seats["district"]) != set(DISTRICTS_SHARAN.values()):
        raise ValueError("2006 districts differ from the fixed table")
    code = {hindi: english for english, hindi in DISTRICTS_SHARAN.items()}
    left = source(
        (
            (str(key), DISTRICT_CODES_SHARAN[code[district]], block, name, None)
            for key, district, block, name in seats.select(
                "key", "district", "block", "gram_panchayat"
            ).iter_rows()
        ),
        block_crosswalk("2006 SEC return"),
    )
    found, review = link("2006_sharan", left, source_sharan(sharan))
    pairs = found.with_columns(
        pl.col("left").cast(pl.UInt32), pl.col("right").cast(pl.Int32)
    )
    out = (
        pairs.join(
            sharan.select(
                pl.col("ugp").alias("right"),
                pl.col("district").alias("district_sharan"),
                pl.col("block").alias("block_sharan"),
                pl.col("gram_panchayat").alias("gp_sharan"),
                pl.col("reserved_caste").alias("caste_sharan"),
                pl.col("reserved_woman").alias("woman_sharan"),
            ),
            on="right",
        )
        .join(seats.rename({"key": "left"}), on="left")
        .with_columns(
            gp_latin=pl.col("gram_panchayat").replace_strict(translit, default=None)
        )
        .rename({"right": "ugp"})
        .sort("ugp")
    )
    checks = {
        "gps_sharan": sharan.height,
        "gps_2006": seats.height,
        "linked": out.height,
        **bases(out),
        "to_review": review.height,
        **notice_agreement(out),
    }
    return (
        out.select(
            "ugp",
            "district_sharan",
            "block_sharan",
            "gp_sharan",
            "district",
            "block",
            "gram_panchayat",
            "gp_latin",
            method_beside("gp_latin"),
            "name_log_odds",
            "name_share",
            "link_basis",
        ),
        review,
        checks,
    )


def notice_agreement(links):
    """Does a linked pair carry the same reservation in both sources? Only
    Madhubani's result notices state a mukhiya reservation officially, and the
    reservation plays no part in making the link. The notices' पिछड़ा वर्ग (BC)
    is compared with Sharan's EBC. The baseline is what pairing the same two
    sets of gram panchayats at random would give."""
    official = (
        pl.read_parquet(INPUTS["seats_2006"])
        .filter(
            (pl.col("office") == "mukhiya")
            & (pl.col("source_document") == "result_notice")
            & pl.col("reserved_caste").is_not_null()
            & pl.col("reserved_woman").is_not_null()
        )
        .group_by("district", "block", "gram_panchayat")
        .agg(
            pl.col("reserved_caste").n_unique().alias("readings"),
            pl.col("reserved_caste").first().replace("BC", "EBC").alias("caste"),
            pl.col("reserved_woman").first().alias("woman"),
            pl.col("reserved_woman").n_unique().alias("woman_readings"),
        )
        .filter((pl.col("readings") == 1) & (pl.col("woman_readings") == 1))
    )
    both = links.join(official, on=["district", "block", "gram_panchayat"])
    same = (pl.col("caste") == pl.col("caste_sharan")) & (
        pl.col("woman") == pl.col("woman_sharan")
    )
    ours = both.group_by("caste", "woman").agg(a=pl.len())
    theirs = both.group_by(
        pl.col("caste_sharan").alias("caste"), pl.col("woman_sharan").alias("woman")
    ).agg(b=pl.len())
    chance = (
        ours.join(theirs, on=["caste", "woman"])
        .select((pl.col("a") * pl.col("b")).sum() / both.height**2)
        .item()
    )
    return {
        "notice_gps": official.height,
        "notice_gps_linked": both.height,
        "reservation_agreement": round(both.select(same.mean()).item(), 4),
        "reservation_agreement_random_pairing": round(chance, 4),
        "caste_agreement": round(
            both.select((pl.col("caste") == pl.col("caste_sharan")).mean()).item(), 4
        ),
        "woman_agreement": round(
            both.select((pl.col("woman") == pl.col("woman_sharan")).mean()).item(), 4
        ),
    }


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(table, path):
    # A rebuild that changes nothing keeps the published bytes: downstream
    # studies pin these files by checksum.
    if path.exists() and pl.read_parquet(path).equals(table):
        return {"path": path.name, "rows": table.height, "sha256": sha(path)}
    temp = path.with_suffix(".tmp")
    table.write_parquet(temp, compression="zstd")
    temp.replace(path)
    return {"path": path.name, "rows": table.height, "sha256": sha(path)}


def transliterate(out=TRANSLITERATIONS):
    """Romanize every distinct Devanagari GP name the links read. Needs the
    `transliterate` dependency group (indicate and PyTorch)."""
    import indicate

    names = set(
        pl.read_parquet(INPUTS["reservations_2021"])
        .filter(pl.col("post_id") == 3)["panchayat"]
        .drop_nulls()
    )
    names |= set(pl.read_parquet(INPUTS["winners_2011"])["panchayat_raw"].drop_nulls())
    names |= set(
        pl.read_parquet(INPUTS["seats_2006"])
        .filter(pl.col("office") == "mukhiya")["gram_panchayat"]
        .drop_nulls()
    )
    # Names already romanized keep their reading, so adding a source cannot
    # move the links built on the earlier ones.
    done = transliterations(out) if out.exists() else {}
    if done and version("indicate") != generator(out)["indicate"]:
        raise SystemExit("indicate differs from the version that made the table")
    names = sorted(names - set(done))
    latin = []
    # Batches bound memory; one call on all names was killed for memory.
    for start in range(0, len(names), 200):
        batch = names[start : start + 200]
        latin += indicate.transliterate_batch(batch, source="hindi", engine=["model"])
    done.update(zip(names, latin, strict=True))
    table = pl.DataFrame(
        {"native": sorted(done), "latin": [done[n] for n in sorted(done)]}
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    info = write(table, out)
    info["generator"] = {"indicate": version("indicate"), "engine": "model"}
    (out.parent / "place_transliterations.json").write_text(
        json.dumps(info, indent=2) + "\n"
    )


def build(out=OUT):
    translit = transliterations()
    l1621, r1621, c1621 = link_2016_2021(translit)
    l1116, r1116, c1116 = link_2011_2016(translit)
    l06, r06, c06 = link_2006_sharan(translit)
    l0616, r0616, c0616 = link_2006_2016(l1116)
    manifest = {
        "purpose": (
            "Research crosswalks between Mukhiya seats of different elections. "
            "A link asserts that names agree inside the same block, not that "
            "boundaries are unchanged."
        ),
        "matcher": {
            "preclink": version("preclink"),
            "margin": places.MARGIN,
            "name_share": places.NAME_SHARE,
            "letter_costs_sha256": sha(places.COSTS),
        },
        "inputs": {
            str(p): sha(p)
            for p in [*INPUTS.values(), TRANSLITERATIONS, BLOCKS, EXCEPTIONS]
        },
        "code_sha256": {Path(f).name: sha(f) for f in (__file__, places.__file__)},
        "validation": {
            "mukhiya_2016_2021": c1621,
            "mukhiya_2011_2016": c1116,
            "mukhiya_2006_sharan": c06,
            "mukhiya_2006_2016": c0616,
        },
        "files": [
            write(l1621, out / "mukhiya_2016_2021.parquet"),
            write(l1116, out / "mukhiya_2011_2016.parquet"),
            write(l06, out / "mukhiya_2006_sharan.parquet"),
            write(l0616, out / "mukhiya_2006_2016.parquet"),
        ],
    }
    pl.concat([r1621, r1116, r0616, r06]).write_csv(REVIEW)
    (out / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    )
    print(json.dumps(manifest["validation"], indent=2))


def check(out=OUT):
    manifest = json.loads((out / "MANIFEST.json").read_text())
    for path, digest in manifest["inputs"].items():
        if sha(path) != digest:
            raise ValueError(f"Input changed since the link was built: {path}")
    for info in manifest["files"]:
        table = pl.read_parquet(out / info["path"])
        if sha(out / info["path"]) != info["sha256"] or table.height != info["rows"]:
            raise ValueError(f"{info['path']} differs from its manifest")
    l1621 = pl.read_parquet(out / "mukhiya_2016_2021.parquet")
    l1116 = pl.read_parquet(out / "mukhiya_2011_2016.parquet")
    l06 = pl.read_parquet(out / "mukhiya_2006_sharan.parquet")
    l0616 = pl.read_parquet(out / "mukhiya_2006_2016.parquet")
    for table, keys in [
        (l1621, [["district_code", "block_code", "unit_code"], ["unit_id_2021"]]),
        (l1116, [["record_id_2011"], ["district_code", "block_code", "unit_code"]]),
        (l06, [["ugp"], ["district", "block", "gram_panchayat"]]),
        (l0616, [["ugp"], ["district_code", "block_code", "unit_code"]]),
    ]:
        for key in keys:
            if table.select(key).is_duplicated().any():
                raise ValueError(f"Link is not one-to-one on {key}")
    print("Linkage files match their manifest and are one-to-one.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["transliterate", "build", "check"])
    stage = parser.parse_args().stage
    {"transliterate": transliterate, "build": build, "check": check}[stage]()


if __name__ == "__main__":
    main()
