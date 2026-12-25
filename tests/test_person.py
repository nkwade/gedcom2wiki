from gedcom2wiki.gedcom.model import Fact, Person
from gedcom2wiki.gedcom.tags import GedcomTag


def test_person_creation():
    main_fact = Fact(0, GedcomTag.INDI, "I1")
    name_fact = Fact(1, GedcomTag.NAME, "John /Doe/")
    birth_fact = Fact(1, GedcomTag.BIRT, "")
    birth_date_fact = Fact(2, GedcomTag.DATE, "1 JAN 1990")
    birth_fact.sub_facts.append(birth_date_fact)
    main_fact.sub_facts.append(name_fact)
    main_fact.sub_facts.append(birth_fact)

    person = Person.from_record(main_fact)

    assert person.xref_id == "I1"
    assert person.name == "John Doe"
    assert person.birth_date == "1 JAN 1990"
