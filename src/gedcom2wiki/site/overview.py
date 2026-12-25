"""Work out what to show on the home page."""

import json
from collections import defaultdict
from dataclasses import dataclass

from gedcom2wiki.gedcom.dates import extract_year, parse_date
from gedcom2wiki.gedcom.model import FamilyTree, Person
from gedcom2wiki.gedcom.tags import GedcomTag

MAX_AGE = 110  # older is more likely to be a mistake than a record


@dataclass(frozen=True, slots=True)
class Highlight:
    label: str
    person: str
    detail: str


def highlights(tree: FamilyTree) -> list[Highlight]:
    """Return a few people worth starting with, each for a different reason."""
    if not tree.persons:
        return []
    found = [Highlight("First in the file", next(iter(tree.persons)), "")]

    descendants = {i: _count_descendants(i, tree) for i in _founders(tree)}
    if best := max(descendants, key=lambda i: descendants[i], default=None):
        count = descendants[best]
        found.append(Highlight("Most descendants", best, f"{count:,} in this tree"))

    children = {
        i: len({c for f in p.fams for c in tree.families[f].children})
        for i, p in tree.persons.items()
    }
    best = max(children, key=lambda i: children[i])
    if children[best] > 1:
        found.append(Highlight("Most children", best, f"{children[best]} children"))

    ages = {i: age for i, p in tree.persons.items() if (age := _age(p)) is not None}
    if best := max(ages, key=lambda i: ages[i], default=None):
        found.append(Highlight("Longest life", best, f"about {ages[best]} years"))

    births = {
        i: year
        for i, p in tree.persons.items()
        if (year := extract_year(p.birth_date)) is not None
    }
    if best := min(births, key=lambda i: births[i], default=None):
        found.append(Highlight("Earliest birth", best, f"born {births[best]}"))
    return found


def _age(person: Person) -> int | None:
    birth, death = extract_year(person.birth_date), extract_year(person.death_date)
    if birth is None or death is None or not 0 <= death - birth <= MAX_AGE:
        return None
    return death - birth


def _founders(tree: FamilyTree) -> list[str]:
    """Return the people without parents; nobody has more descendants than they do."""
    return [
        i
        for i, person in tree.persons.items()
        if person.fams
        and not any(
            parent in tree.persons
            for family in person.famc
            for parent in tree.families[family].parents
        )
    ]


def _count_descendants(person_id: str, tree: FamilyTree) -> int:
    seen = {person_id}
    waiting = [person_id]
    while waiting:
        for family_id in tree.persons[waiting.pop()].fams:
            for child in tree.families[family_id].children:
                if child in tree.persons and child not in seen:
                    seen.add(child)
                    waiting.append(child)
    return len(seen) - 1


def days_script(tree: FamilyTree) -> str:
    """Return the events with an exact date as a script, by month and day.

    "12-25": [[year, "Birth of", [[person ID, name], ...]], ...]
    """
    days: dict[str, list[tuple[int, str, list[tuple[str, str]]]]] = defaultdict(list)

    def add(date: str | None, label: str, persons: list[str]) -> None:
        exact, year = parse_date(date), extract_year(date)
        if exact and exact.month and exact.day and year and persons:
            key = f"{exact.month:02}-{exact.day:02}"
            people = [(i, tree.persons[i].display_name) for i in persons]
            days[key].append((year, label, people))

    for person_id, person in tree.persons.items():
        add(person.birth_date, "Birth of", [person_id])
        add(person.death_date, "Death of", [person_id])
    for family in tree.families.values():
        spouses = [i for i in family.parents if i in tree.persons]
        for fact in family.facts:
            if fact.tag is GedcomTag.MARR:
                add(fact.date, "Marriage of", spouses)
    data = {day: sorted(events) for day, events in sorted(days.items())}
    return f"window.FAMILY_DAYS = {json.dumps(data, separators=(',', ':'))};\n"
