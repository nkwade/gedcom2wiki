import logging

import pytest

from gedcom2wiki.gedcom.parser import GedcomError, decode, parse_text
from gedcom2wiki.gedcom.tags import GedcomTag


def note(lines: str) -> str:
    tree = parse_text(f"0 HEAD\n0 @I1@ INDI\n1 NOTE {lines}\n0 TRLR")
    return tree.persons["@I1@"].facts[0].value


def test_last_record_is_kept():
    tree = parse_text("0 HEAD\n0 @I1@ INDI\n1 NAME Ann")
    assert tree.persons["@I1@"].name == "Ann"
    assert parse_text("0 HEAD\n0 TRLR").trailer is not None


def test_cont_and_conc_extend_the_value():
    assert note("one\n2 CONC _two\n2 CONT three\n2 CONT\n2 CONT four") == (
        "one_two\nthree\n\nfour"
    )


def test_conc_keeps_the_space_at_a_split():
    assert note("a long \n2 CONC line") == "a long line"


def test_raw_line_breaks_continue_the_value():
    assert note("one\ntwo\n1901 was a year") == "one\ntwo\n1901 was a year"


def test_text_that_looks_like_a_line_is_not_a_fact():
    assert note("one\n12 MEN went") == "one\n12 MEN went"


def test_spacing_around_values_is_dropped():
    tree = parse_text(
        "0 HEAD\n0 @I1@ INDI\n1 BIRT\n2 DATE        1306 \n0 @F1@ FAM\n1 HUSB @I1@ "
    )
    assert tree.persons["@I1@"].birth_date == "1306"
    assert tree.persons["@I1@"].fams == ["@F1@"]


def test_facts_nest_by_level():
    tree = parse_text(
        "0 HEAD\n0 @I1@ INDI\n1 BIRT\n2 DATE 1900\n2 SOUR @S1@\n3 PAGE 4\n1 SEX F"
    )
    birth, sex = tree.persons["@I1@"].facts
    assert [f.tag for f in birth.sub_facts] == [GedcomTag.DATE, GedcomTag.SOUR]
    assert birth.sub_facts[1].value_of(GedcomTag.PAGE) == "4"
    assert sex.value == "F"


def test_names_have_normal_spacing():
    tree = parse_text("0 HEAD\n0 @I1@ INDI\n1 NAME Victoria  /Hanover/ ")
    assert tree.persons["@I1@"].name == "Victoria Hanover"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "cp1252"])
def test_decode(encoding):
    assert decode("0 HEAD\n1 NOTE Café".encode(encoding)) == "0 HEAD\n1 NOTE Café"


@pytest.mark.parametrize("character", ["é", "“", "😀"])
@pytest.mark.parametrize("newline", [b"\n", b"\r\n", b"\r"])
def test_decode_rejoins_characters_split_by_conc(character, newline):
    encoded = character.encode()
    for cut in range(1, len(encoded)):
        lines = [
            b"0 HEAD",
            b"0 @I1@ INDI",
            b"1 NOTE Caf\xc3\xa9 " + encoded[:cut],
            b"2 CONC " + encoded[cut:] + b"end",
        ]
        tree = parse_text(decode(newline.join(lines)))
        assert tree.persons["@I1@"].facts[0].value == f"Café {character}end"


def test_shared_notes_and_photos_are_followed():
    tree = parse_text(
        """0 HEAD
0 @I1@ INDI
1 NOTE @N1@
2 SOUR @S1@
1 OBJE @O1@
1 NOTE @N404@
0 @N1@ NOTE First line
1 CONT second line
1 NOTE @N1@
0 @O1@ OBJE
1 FILE http://x/1
2 FORM jpg
0 TRLR"""
    )
    note, _, missing = tree.persons["@I1@"].facts
    assert note.value == "First line\nsecond line"
    assert note.sub_facts[0].tag is GedcomTag.SOUR
    assert note.sub_facts[1].value == "@N1@"  # a loop is not followed
    assert missing.value == "@N404@"
    assert tree.persons["@I1@"].photo_urls == ["http://x/1"]


def test_underscores_in_names_are_spaces():
    tree = parse_text("0 HEAD\n0 @I1@ INDI\n1 NAME Edward_VII  /of_Wettin/")
    assert tree.persons["@I1@"].name == "Edward VII of Wettin"
    assert tree.persons["@I1@"].surname == "of Wettin"


def test_empty_file_is_an_error():
    with pytest.raises(GedcomError):
        parse_text("")


def test_unknown_tags_are_logged(caplog):
    with caplog.at_level(logging.INFO):
        parse_text("0 HEAD\n1 ZZZZ value")
    assert "'ZZZZ': 1" in caplog.text


def test_royal_tree(royal_tree):
    assert len(royal_tree.persons) == 3010
    assert len(royal_tree.families) == 1422
    assert royal_tree.trailer is not None
    assert royal_tree.persons["@I1@"].name == "Victoria Hanover"
