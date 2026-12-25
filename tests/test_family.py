from gedcom2wiki.gedcom.model import Fact, Family
from gedcom2wiki.gedcom.tags import GedcomTag


def test_family_creation():
    main_fact = Fact(0, GedcomTag.FAM, "F1")
    husb_fact = Fact(1, GedcomTag.HUSB, "I1")
    wife_fact = Fact(1, GedcomTag.WIFE, "I2")
    child_fact = Fact(1, GedcomTag.CHIL, "I3")

    main_fact.sub_facts.extend([husb_fact, wife_fact, child_fact])
    fam = Family.from_record(main_fact)

    assert fam.xref_id == "F1"
    assert fam.husb == "I1"
    assert fam.wife == "I2"
    assert fam.children == ["I3"]
