import pytest

from gedcom2wiki.gedcom.dates import extract_year
from gedcom2wiki.gedcom.parser import parse_text
from gedcom2wiki.validation import Category, validate


@pytest.mark.parametrize(
    ("date", "year"),
    [
        ("1 JAN 1900", 1900),
        ("ABT 954", 954),
        ("BET 1900 AND 1910", 1900),
        ("11 FEB 1699/00", 1699),
        ("12 JAN", None),
        ("300 B.C.", None),
        ("", None),
        (None, None),
    ],
)
def test_extract_year(date, year):
    assert extract_year(date) == year


def person(person_id: str, birth: str = "", death: str = "", name: str = "A B") -> str:
    lines = [f"0 @{person_id}@ INDI", f"1 NAME {name}"]
    lines += ["1 BIRT", f"2 DATE {birth}"] if birth else []
    lines += ["1 DEAT", f"2 DATE {death}"] if death else []
    return "\n".join(lines) + "\n"


def issues(text: str, category: Category):
    return validate(parse_text(text)).get(category, [])


def test_parent_too_young():
    family = "0 @F1@ FAM\n1 WIFE @I1@\n1 CHIL @I2@\n"
    [issue] = issues(
        person("I1", "1900") + person("I2", "1905") + family, Category.GENERATION_GAP
    )
    assert issue.persons == ("@I1@",)
    assert "at age 5" in issue.message
    assert not issues(
        person("I1", "1900") + person("I2", "1925") + family, Category.GENERATION_GAP
    )


def test_lifespans_and_future_dates():
    assert issues(person("I1", "1700", "1900"), Category.LIFESPAN)
    assert issues(person("I1", "1700"), Category.LIFESPAN)
    assert not issues(person("I1", "1700", "1760"), Category.LIFESPAN)
    assert issues(person("I1", "9999"), Category.INVALID_DATE)


def test_duplicates():
    [issue] = issues(person("I1", "1900") + person("I2", "1900"), Category.DUPLICATE)
    assert issue.persons == ("@I1@", "@I2@")


def test_edge_cases(edge_tree):
    found = validate(edge_tree)
    [loop] = found[Category.CYCLE]
    assert set(loop.persons) == {"@I3@", "@I4@"}
    assert len(found[Category.BROKEN_LINK]) == 2
    assert [i.persons for i in found[Category.UNLINKED]] == [("@I5@",)]
    assert [i.persons for i in found[Category.NO_NAME]] == [("@I5@",)]
    assert [i.persons for i in found[Category.NO_DEATH]] == [("@I2@",)]
