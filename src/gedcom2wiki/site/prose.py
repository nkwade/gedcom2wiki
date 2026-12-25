"""Write the opening paragraph of a person's page from the recorded facts.

It repeats names instead of using pronouns, as the file may not say which are right.
"""

from collections.abc import Callable

from markupsafe import Markup

from gedcom2wiki.gedcom.dates import age_between, date_phrase, sort_key
from gedcom2wiki.gedcom.model import Fact, Family, FamilyTree, Person
from gedcom2wiki.gedcom.tags import GedcomTag
from gedcom2wiki.timeline import child_word

NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
COMMA = Markup(", ")

type Link = Callable[[str], Markup]


def lead(
    person: Person, tree: FamilyTree, person_link: Link, place_link: Link
) -> Markup:
    """Summarize a life in a few sentences, or return nothing if little is known."""

    def when_and_where(fact: Fact | None) -> Markup:
        if fact is None:
            return Markup()
        parts = [Markup(" {}").format(date_phrase(fact.date))] if fact.date else []
        parts += [Markup(" in {}").format(place_link(fact.place))] if fact.place else []
        return Markup().join(parts)

    def known(ids: list[str]) -> list[Markup]:
        return [
            person_link(i) for i in ids if i in tree.persons and i != person.xref_id
        ]

    name = short_name(person)
    sentences: list[Markup] = []

    # "Victoria Hanover, Queen of England, was born on ..., the daughter of A and B."
    birth = when_and_where(person.first(GedcomTag.BIRT))
    parents = [p for i in person.famc for p in known(tree.families[i].parents)]
    full_name = person.name or "This person"
    subject = Markup("<b>{}</b>").format(full_name)
    if person.title:
        subject += Markup(", {},").format(person.title)
    child_of = Markup("the {} of {}").format(child_word(person), join(parents))
    if birth and parents:
        sentences.append(subject + Markup(" was born{}, ").format(birth) + child_of)
    elif birth:
        sentences.append(subject + Markup(" was born{}").format(birth))
    elif parents:
        sentences.append(subject + Markup(" was ") + child_of)

    couples = sorted((tree.families[i] for i in person.fams), key=_marriage_order)
    married = [f for f in couples if f.first(GedcomTag.MARR) and known(f.parents)]
    start = Markup("{}").format(name) if sentences else subject
    if len(married) == 1:
        [family] = married
        text = Markup("{} married {}{}").format(
            start,
            join(known(family.parents)),
            when_and_where(family.first(GedcomTag.MARR)),
        )
        if count := _children(family, tree):
            text += Markup(", and they had {}").format(count)
        sentences.append(text)
    elif married:
        partners = [
            Markup("{}{}").format(
                join(known(f.parents)), _in_year(f.first(GedcomTag.MARR))
            )
            for f in married
        ]
        sentences.append(
            Markup("{} married {} times: {}").format(
                start, number(len(married)), join(partners)
            )
        )
    for family in couples:
        if family in married and len(married) == 1:
            continue
        partners, count = known(family.parents), _children(family, tree)
        if partners and count:
            start = Markup("{}").format(name) if sentences else subject
            sentences.append(
                Markup("{} and {} had {}").format(start, join(partners), count)
            )

    death, burial = person.first(GedcomTag.DEAT), person.first(GedcomTag.BURI)
    if person.is_deceased and (when_and_where(death) or when_and_where(burial)):
        start = Markup("{}").format(name) if sentences else subject
        text = Markup("{} died{}").format(start, when_and_where(death))
        if age := age_between(person.birth_date, person.death_date):
            text += Markup(", at the age of {}").format(age)
        if where := when_and_where(burial):
            text += Markup(", and was buried{}").format(where)
        sentences.append(text)
    return Markup(" ").join(s if s.endswith(".") else s + "." for s in sentences)


def short_name(person: Person) -> str:
    """Return the first name, or the full one if that does not look like a name."""
    first = (person.name or "This person").split()[0]
    return (
        first
        if first.isalpha() and len(first) > 1 and person.name
        else (person.name or "This person")
    )


def join(items: list[Markup]) -> Markup:
    """Join as a sentence does: "A", "A and B" or "A, B and C"."""
    if len(items) < 2:
        return Markup().join(items)
    return COMMA.join(items[:-1]) + Markup(" and ") + items[-1]


def number(count: int) -> str:
    return NUMBERS[count] if count < len(NUMBERS) else str(count)


def _marriage_order(family: Family) -> tuple[bool, tuple[int, int, int]]:
    marriage = family.first(GedcomTag.MARR)
    date = marriage.date if marriage else None
    return date is None, sort_key(date)


def _children(family: Family, tree: FamilyTree) -> str:
    count = sum(child in tree.persons for child in family.children)
    if not count:
        return ""
    return "one child" if count == 1 else f"{number(count)} children"


def _in_year(fact: Fact | None) -> Markup:
    if fact is None or not fact.date:
        return Markup()
    return Markup(" {}").format(date_phrase(fact.date))
