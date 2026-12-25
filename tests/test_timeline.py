from gedcom2wiki.gedcom.parser import parse_text
from gedcom2wiki.gedcom.tags import GedcomTag
from gedcom2wiki.timeline import life_events, life_periods


def periods(text: str, **options) -> dict[str, list[GedcomTag]]:
    person = parse_text(f"0 HEAD\n0 @I1@ INDI\n{text}").persons["@I1@"]
    return {p.title: [f.tag for f in p.facts] for p in life_periods(person, **options)}


def test_facts_are_grouped_and_ordered():
    text = """1 DEAT
2 DATE 1980
1 GRAD
2 DATE 1922
1 OCCU Baker
1 BIRT
2 DATE 1900
1 CHR
2 DATE 1901
1 RIN 7"""
    assert periods(text) == {
        "Early Life": [GedcomTag.BIRT, GedcomTag.CHR],
        "Mid Life": [GedcomTag.GRAD],
        "Late Life": [GedcomTag.DEAT],
        "Other Facts": [GedcomTag.OCCU],
    }
    assert "Late Life" not in periods(text, skip=[GedcomTag.DEAT])


def test_without_a_birth_year_everything_is_other():
    assert periods("1 GRAD\n2 DATE 1922") == {"Other Facts": [GedcomTag.GRAD]}


FAMILY = """0 HEAD
0 @I1@ INDI
1 BIRT
2 DATE 1 MAY 1900
1 DEAT
2 DATE 1960
1 BURI
2 DATE 1960
0 @I2@ INDI
1 SEX M
1 DEAT
2 DATE 1950
0 @I3@ INDI
1 SEX F
1 BIRT
2 DATE 3 JUN 1925
1 DEAT
2 DATE 1970
0 @I4@ INDI
1 DEAT
2 DATE 1890
0 @F1@ FAM
1 WIFE @I1@
1 HUSB @I2@
1 CHIL @I3@
1 MARR
2 DATE 2 APR 1921
0 @F2@ FAM
1 HUSB @I4@
1 CHIL @I1@
"""


def test_events_include_the_close_family():
    tree = parse_text(FAMILY)
    periods = life_events(tree.persons["@I1@"], tree)
    assert [(p.title, p.first_year, p.last_year) for p in periods] == [
        ("Early Life", 1900, 1918),
        ("Mid Life", 1919, 1960),
    ]
    events = [(e.label, e.relatives, e.age) for p in periods for e in p.facts]
    assert events == [
        ("Birth", [], None),
        ("Marriage to", ["@I2@"], "20"),
        ("Birth of daughter", ["@I3@"], "25"),
        ("Death of husband", ["@I2@"], "about 50"),
        ("Death", [], "about 60"),
        ("Burial", [], "about 60"),
    ]
