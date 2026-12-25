"""Estimate when people without a birth date were born."""

from collections.abc import Iterator

from gedcom2wiki.gedcom.dates import extract_year
from gedcom2wiki.gedcom.model import FamilyTree, Person
from gedcom2wiki.gedcom.tags import GedcomTag

GENERATION = 28  # typical years between a parent and a child
# Typical ages at events. Being off by decades is fine: the estimates only have
# to tell apart people who can be alive from those who cannot.
TYPICAL_AGE = {
    GedcomTag.BIRT: 0,
    GedcomTag.CHR: 0,
    GedcomTag.BAPM: 0,
    GedcomTag.DEAT: 60,
    GedcomTag.BURI: 60,
}
OTHER_EVENT_AGE = 25


def estimate_birth_years(tree: FamilyTree) -> dict[str, int]:
    """Return a birth year for everyone that has one or has a relative with one."""
    years = {
        person_id: min(own)
        for person_id, person in tree.persons.items()
        if (own := list(_own_years(person, tree)))
    }
    # Spread outward one step at a time, so the closest dated relatives decide
    waiting = [i for i in tree.persons if i not in years]
    while waiting:
        found = {
            person_id: round(sum(guesses) / len(guesses))
            for person_id in waiting
            if (guesses := list(_from_relatives(tree.persons[person_id], tree, years)))
        }
        if not found:
            break
        years |= found
        waiting = [i for i in waiting if i not in found]
    return years


def _own_years(person: Person, tree: FamilyTree) -> Iterator[int]:
    if (birth := extract_year(person.birth_date)) is not None:
        yield birth
        return
    family_facts = [f for i in person.fams for f in tree.families[i].facts]
    for fact in (*person.facts, *family_facts):
        if (year := extract_year(fact.date)) is not None:
            yield year - TYPICAL_AGE.get(fact.tag, OTHER_EVENT_AGE)


def _from_relatives(
    person: Person, tree: FamilyTree, years: dict[str, int]
) -> Iterator[int]:
    as_child = [tree.families[i] for i in person.famc]
    as_parent = [tree.families[i] for i in person.fams]
    relatives = (
        (GENERATION, (i for family in as_child for i in family.parents)),
        (0, (i for family in as_child for i in family.children)),
        (0, (i for family in as_parent for i in family.parents)),
        (-GENERATION, (i for family in as_parent for i in family.children)),
    )
    for difference, ids in relatives:
        yield from (years[i] + difference for i in ids if i in years)
