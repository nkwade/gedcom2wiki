from gedcom2wiki.gedcom.model import Fact, Family, FamilyTree, Person, Sex, Source
from gedcom2wiki.gedcom.tags import GedcomTag


def fact(tag: str, value: str = "", *subs: Fact) -> Fact:
    return Fact(0, GedcomTag[tag], value, list(subs))


def test_unknown_tag_becomes_other():
    assert GedcomTag.parse("ZZZZ") is GedcomTag.OTHER


def test_person():
    person = Person.from_record(
        fact(
            "INDI",
            "I1",
            fact("NAME", "John /Doe/"),
            fact("SEX", "M"),
            fact("BIRT", "", fact("DATE", "1 JAN 1990"), fact("PLAC", "Austin")),
        )
    )
    assert person.name == "John Doe"
    assert person.sex is Sex.M
    assert person.birth_date == "1 JAN 1990"
    assert person.facts[2].place == "Austin"
    assert person.death == "Alive"


def test_surname_without_a_space_before_it():
    person = Person.from_record(fact("INDI", "I1", fact("NAME", "Mary/Windsor/")))
    assert (person.name, person.surname) == ("Mary Windsor", "Windsor")


def test_no_divorce_is_not_shown():
    assert fact("DIV", "Y").is_visible
    assert not fact("DIV", "N").is_visible


def test_place_spacing():
    assert fact("BIRT", "", fact("PLAC", "Windsor,,Berks, England")).place == (
        "Windsor, Berks, England"
    )
    assert fact("BIRT", "", fact("PLAC", ",,")).place is None


def test_death_with_and_without_a_date():
    dead = Person.from_record(fact("INDI", "I1", fact("DEAT", "Y")))
    dated = Person.from_record(
        fact("INDI", "I2", fact("DEAT", "", fact("DATE", "1950")))
    )
    assert dead.death == "Dead"
    assert dated.death == "1950"
    assert dated.is_deceased


def test_source():
    source = Source.from_record(
        fact("SOUR", "S1", fact("TITL", "Title"), fact("PUBL", "Publisher"))
    )
    assert source.display_name == "Title"
    assert source.publisher == "Publisher"
    assert source.facts == []


def test_family_keeps_only_links_with_details_as_facts():
    family = Family.from_record(
        fact(
            "FAM",
            "F1",
            fact("HUSB", "I1"),
            fact("WIFE", "I2"),
            fact("CHIL", "I3", fact("NOTE", "adopted")),
            fact("MARR"),
        )
    )
    assert (family.husb, family.wife, family.children) == ("I1", "I2", ["I3"])
    assert [f.tag for f in family.facts] == [GedcomTag.CHIL, GedcomTag.MARR]


def test_tree_links_families():
    tree = FamilyTree.from_records(
        [
            fact("INDI", "I1", fact("NAME", "Ann")),
            fact("INDI", "I2", fact("NAME", "Bob")),
            fact("INDI", "I3"),
            fact(
                "FAM", "F1", fact("HUSB", "I2"), fact("WIFE", "I1"), fact("CHIL", "I3")
            ),
        ]
    )
    assert tree.persons["I1"].fams == ["F1"]
    assert tree.persons["I2"].fams == ["F1"]
    assert tree.persons["I3"].famc == ["F1"]
    assert tree.families["F1"].name == "Bob and Ann"


def test_unlisted_sex_values_do_not_crash():
    assert Sex.parse("X") is Sex.X
    assert Sex.parse("m") is Sex.M
    assert Sex.parse("") is Sex.U
    assert Sex.parse("?") is Sex.U


def test_family_with_missing_people():
    tree = FamilyTree.from_records(
        [
            fact("INDI", "I1", fact("NAME", "Ann")),
            fact("FAM", "F1", fact("HUSB", "I404"), fact("WIFE", "I1")),
            fact("FAM", "F2", fact("HUSB", "I404"), fact("CHIL", "I405")),
        ]
    )
    assert tree.families["F1"].name == "Ann"
    assert tree.families["F2"].name == "Unknown"


def test_photo_urls_in_both_gedcom_layouts():
    person = Person.from_record(
        fact(
            "INDI",
            "I1",
            fact("OBJE", "", fact("FORM", "jpg"), fact("FILE", "http://x/1")),
            fact("OBJE", "", fact("FILE", "http://x/2", fact("FORM", "PNG"))),
            fact("OBJE", "", fact("FORM", "pdf"), fact("FILE", "http://x/3")),
        )
    )
    assert person.photo_urls == ["http://x/1", "http://x/2"]


def test_people_without_a_name():
    assert Person.from_record(fact("INDI", "I1")).display_name == "Unknown name"
    duke = Person.from_record(fact("INDI", "I1", fact("TITL", "Duke")))
    assert duke.display_name == "Unknown name (Duke)"
