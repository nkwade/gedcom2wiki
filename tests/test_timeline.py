from gedcom2wiki.gedcom.parser import parse_text
from gedcom2wiki.gedcom.tags import GedcomTag
from gedcom2wiki.timeline import life_periods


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
