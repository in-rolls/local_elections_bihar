"""Place names as the 2006, 2011, 2016 and 2021 sources print them."""

import csv

import pytest

from local_elections_bihar.linkage import mukhiya, places

BLOCK = "001"


def linked(left, right, script="hindi_english", wards=(None, None)):
    """Link two lists of names printed in one block; returns name pairs."""
    sides = []
    for names, count in zip((left, right), wards, strict=True):
        sides.append(
            mukhiya.source([(n, "29", BLOCK, n, count) for n in names], crosswalk=None)
        )
    pairs, _ = mukhiya.link("test", *sides, script)
    return dict(pairs.select("left", "right").iter_rows())


def read(name):
    return mukhiya.read_names([("k", BLOCK, name, None)])["k"]


def test_usual_respellings_link():
    pairs = {
        "वाजिदपुर": "BAJIDPUR",
        "शंकरडीह": "Shankardih",
        "पररिया": "Padriya",
        "बड़गाॅव": "BARGAON",
        "मङवा": "Marwa",
        "गम् भीरपुर": "GAMBHIRPUR",
    }
    assert linked(pairs, pairs.values()) == pairs


def test_numbers_must_be_equal_in_any_script():
    assert linked(["दरियापुर-२"], ["Dariyapur-1"]) == {}
    assert linked(["दरियापुर-२", "दरियापुर-1"], ["Dariyapur-02", "Dariyapur 1"]) == {
        "दरियापुर-२": "Dariyapur-02",
        "दरियापुर-1": "Dariyapur 1",
    }
    # the 0 of an abbreviation is not a number
    assert read("उ0 भवानीपुर").numbers == ()


def test_a_roman_numeral_needs_a_numbered_twin():
    names = places.roman_sections(["siwan i", "siwan ii", "chikali (vi)", "rampur v"])
    assert names == {"siwan i": ("siwan", 1), "siwan ii": ("siwan", 2)}
    assert linked(["सिवान 1", "सिवान 2"], ["SIWAN-I", "SIWAN-II"]) == {
        "सिवान 1": "SIWAN-I",
        "सिवान 2": "SIWAN-II",
    }


def test_a_roman_numeral_after_a_hyphen_needs_no_twin():
    assert read("GOVINDPUR-II").numbers == (2,)
    assert read("RAMPUR-V").numbers == ()
    assert linked(["गोविन्दपुर 2"], ["GOVINDPUR-II"]) == {"गोविन्दपुर 2": "GOVINDPUR-II"}


def test_filler_and_list_serials_come_off():
    assert places.clean("कोरई पं0") == places.clean("ग्राम पंचायत कोरई")
    assert read("पं0 पंडारक").qualifiers == {"west"}
    listed = ["01 महमदा", "02 सराय", "03 बनसोही", "04 बिठुना", "05 शंकरपुर"]
    assert places.prints_serials(listed)
    assert places.clean(listed[0], listed=True) == "महमदा"
    assert places.clean("लढ29 चौकीहसन", listed=True) == "चौकीहसन"
    assert places.clean("उ0 भवानीपुर", listed=True) == "उ0 भवानीपुर"
    # alone, a leading number may be the name: Rajasthan has 28 Gb
    assert not places.prints_serials(["28 Gb", "Rampur", "Belwa", "Kurma", "Satha"])


def test_short_names_need_a_closer_match():
    assert linked(["बेन"], ["Ben"]) == {"बेन": "Ben"}
    assert linked(["नो"], ["So"]) == {}
    assert linked(["बेला"], ["Bera"]) == {}


def test_a_rejected_pair_never_promotes_the_runner_up():
    # both 2016 names prefer one 2021 name; the loser stays unlinked
    assert linked(["रामपुर"], ["Rampur", "Rampura"]) == {"रामपुर": "Rampur"}
    assert linked(["रामपुर", "रामपुर "], ["Rampur"]) == {}


def test_extra_words_need_a_second_fact():
    left, right = ["माधोपुर चतुरी"], ["Madhopur"]
    assert linked(left, right) == {}
    assert linked(left, right, wards=(13, 14)) == {}
    assert linked(left, right, wards=(13, 13)) == {left[0]: right[0]}


def test_word_order_may_differ():
    assert linked(["राजपुर चौरा"], ["Choura Rajpur"]) == {"राजपुर चौरा": "Choura Rajpur"}


def test_opposite_qualifiers_never_pair():
    assert linked(["सकरी पश्चिमी"], ["SAKRI EAST"]) == {}
    assert linked(["सकरी पूर्वी"], ["SAKRI EAST"]) == {"सकरी पूर्वी": "SAKRI EAST"}
    conflict = mukhiya.qualifiers_conflict
    assert not conflict(frozenset({"kalan"}), frozenset({"north"}))
    assert conflict(frozenset({"kalan"}), frozenset({"khurd"}))


def test_a_direction_glued_to_the_name_still_matches():
    assert linked(["उत्तर सेरथु"], ["UTTARSERTHU"]) == {"उत्तर सेरथु": "UTTARSERTHU"}


def test_a_stated_direction_outranks_a_missing_one():
    assert linked(["सिसवा", "प0 सिसवा"], ["SISWA WEST"]) == {"प0 सिसवा": "SISWA WEST"}


def test_every_spelling_of_a_direction_is_read():
    # each is printed by one of the sources
    spellings = {
        "east": "East Purwi Purbee Purw पुर्वी पुरब पूवीँ (E) [E]",
        "west": "West Pashichmi PACHAMAEE Pakshim पशिचमी पश्चमी पंश्चिम पश्विम प0 p0",
        "north": "North utari Utri Uttri उत\u094d\u200dतर उतरी उ0 [N]",
        "south": "South DKSHNI Dchni dachhin DASKHINI DASHIN dsakshin दक्षणी द0",
        "middle": "Middle Madhay Madhy Madhyavarti (M) मध्य मघ्य मद्य म0",
    }
    for direction, words in spellings.items():
        for word in words.split():
            assert read(f"Sanha {word}").qualifiers == {direction}, word
    assert read("E. Saren").qualifiers == {"east"}
    for word in ("पशि\u094d च मी", "पश\u094d ि\u25ccचम"):
        assert read(f"सनहा {word}").qualifiers == {"west"}, word


def test_a_qualifier_glued_to_the_name_is_read():
    read_as = {
        "ALAMNAGARSOUTH": "south",
        "Karhiyapurvi": "east",
        "Chatrauttar": "north",
        "Badwankala": "kalan",
        "Jaitpur kla": "kalan",
        "बड़वानकला": "kalan",
        "घुसिया कला": "kalan",
        "मटिहनिया काला": "kalan",
        "Tiyarakhurd": "khurd",
        "Samaharkhrud": "khurd",
    }
    for name, qualifier in read_as.items():
        assert read(name).qualifiers == {qualifier}, name
    assert read("DEORARH KALA KHURD").qualifiers == {"kalan", "khurd"}
    for name in "CHAKLA SHERCHAKLA चकला शेरचकला सकला कलानौर कलापट्टी".split():
        assert read(name).qualifiers == set(), name


def test_names_that_only_resemble_a_direction_are_left_alone():
    for name in "Pachrukhi Purwa Puraina Utesara Madhopur रामपुरवा उतरैन".split():
        assert read(name).qualifiers == set(), name
    assert read("UTTRA").words == ("uttra",)
    assert read("DAKHIN GAON").words == ("dakhin", "gaon")


def test_a_split_block_is_searched_in_every_part():
    crosswalk = mukhiya.block_crosswalk("2011 district report")
    assert crosswalk["16", "Mairwa"] == ({"001", "011", "012"}, "split")
    # once linked to Bettiah, though its councils are Bhitahan's
    assert crosswalk["01", "Bhitaha"] == ({"003"}, "same")
    left = mukhiya.source([("a", "16", "Mairwa", "नवतन", None)], crosswalk)
    rows = [("b", "16", "001", "NAUTAN", None), ("c", "16", "002", "NAUTAN", None)]
    assert mukhiya.candidates(left, mukhiya.source(rows)) == [("a", "b")]


def test_rows_filed_under_the_wrong_place_are_set_aside():
    crosswalk = mukhiya.block_crosswalk("2006 SEC return")
    rows = [("a", "01", "जन्दाहा", "वसंतपुर", None), ("b", "02", "ढाका", "रामपुर", None)]
    found = mukhiya.source(rows, crosswalk)
    assert set(found.names) == {"b"} and found.blocks["b"] is None


def test_an_exception_stops_the_build_when_its_name_changes(tmp_path, monkeypatch):
    path = tmp_path / "exceptions.csv"
    monkeypatch.setattr(mukhiya, "EXCEPTIONS", path)
    fields = "link left_key left_name right_key right_name decision".split()

    def write(left_name, decision):
        with path.open("w", newline="", encoding="utf-8") as file:
            out = csv.writer(file)
            out.writerow(fields)
            out.writerow(
                ["test", "मो", left_name, "Mohiuddinpur", "Mohiuddinpur", decision]
            )

    write("मो", "same")
    assert linked(["मो"], ["Mohiuddinpur"]) == {"मो": "Mohiuddinpur"}
    write("another name", "same")
    with pytest.raises(ValueError, match="no longer matches"):
        linked(["मो"], ["Mohiuddinpur"])
