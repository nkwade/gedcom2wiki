"""Tell a person's life as events in order, grouped into periods."""

from collections.abc import Collection, Iterator
from dataclasses import dataclass, field

from gedcom2wiki.gedcom.dates import age_between, extract_year, sort_key
from gedcom2wiki.gedcom.model import Fact, Family, FamilyTree, Person, Sex
from gedcom2wiki.gedcom.tags import GedcomTag

ADULT_AGE = 18
SENIOR_AGE = 65
# What to call relatives if the file records their sex
PARENT = {Sex.M: "father", Sex.F: "mother"}
SPOUSE = {Sex.M: "husband", Sex.F: "wife"}
CHILD = {Sex.M: "son", Sex.F: "daughter"}
COUPLE_LABELS = {
    GedcomTag.MARR: "Marriage to",
    GedcomTag.DIV: "Divorce from",
    GedcomTag.ENGA: "Engagement to",
}
LONG_LIFE = 100  # how long to look for events after a birth without a known death

FIRST_TAGS = (GedcomTag.BIRT, GedcomTag.CHR, GedcomTag.BAPM)
LAST_TAGS = (GedcomTag.DEAT, GedcomTag.BURI, GedcomTag.CREM, GedcomTag.PROB)


@dataclass(slots=True)
class LifePeriod[T]:
    title: str
    first_year: int | None = None
    last_year: int | None = None  # None if it is still going on, or not known
    facts: list[T] = field(default_factory=list)


@dataclass(slots=True)
class LifeEvent:
    """Something that happened to a person or to their close family."""

    label: str
    date: str | None
    fact: Fact | None = None
    place: str | None = None
    relatives: list[str] = field(default_factory=list)
    age: str | None = None
    order: int = 0  # among events in the same year


def life_periods(
    person: Person, skip: Collection[GedcomTag] = ()
) -> list[LifePeriod[Fact]]:
    """Return the non-empty periods of a person's life and their facts in order.

    Facts without a usable date, or for people without a birth year, go in "Other Facts".
    """
    facts = [f for f in person.facts if f.tag not in skip and f.is_visible]
    dated = [f for f in facts if extract_year(f.date) is not None]
    if extract_year(person.birth_date) is None:
        dated = []
    periods = _group(person, sorted(dated, key=lambda f: extract_year(f.date) or 0))
    other = LifePeriod("Other Facts", facts=[f for f in facts if f not in dated])
    return [p for p in (*periods, other) if p.facts]


def life_events(person: Person, tree: FamilyTree) -> list[LifePeriod[LifeEvent]]:
    """Return what happened in a person's life, including to their close family."""
    events = [*_own_events(person), *_family_events(person, tree)]
    events.sort(key=_order)
    for event in events:
        if event.fact is None or event.fact.tag not in FIRST_TAGS:
            event.age = age_between(person.birth_date, event.date)
    return _group(person, events)


def _order(event: LifeEvent) -> tuple[int, int, int, int]:
    """Sort by date, but keep births first and deaths last within their year."""
    year, month, day = sort_key(event.date)
    return year, event.order, month, day


def _group[T: (Fact, LifeEvent)](person: Person, items: list[T]) -> list[LifePeriod[T]]:
    """Split dated items, already in order, into the periods of a life."""
    birth = extract_year(person.birth_date)
    if birth is None:
        return [LifePeriod("Life", facts=items)] if items else []
    death = extract_year(person.death_date)
    adult, senior = birth + ADULT_AGE, birth + SENIOR_AGE
    periods = [
        LifePeriod[T]("Early Life", birth, adult),
        LifePeriod[T]("Mid Life", adult + 1, senior),
        LifePeriod[T]("Late Life", senior + 1),
    ]
    if death is not None and death >= birth:
        periods = [p for p in periods if (p.first_year or 0) <= death]
        periods[-1].last_year = death
    for item in items:
        year = extract_year(item.date) or 0
        fits = (p for p in periods if p.last_year is None or year <= p.last_year)
        next(fits, periods[-1]).facts.append(item)
    return [p for p in periods if p.facts]


def _own_events(person: Person) -> Iterator[LifeEvent]:
    for fact in person.facts:
        if not fact.is_visible or extract_year(fact.date) is None:
            continue
        order = 0
        if fact.tag in FIRST_TAGS:
            order = FIRST_TAGS.index(fact.tag) - len(FIRST_TAGS)
        elif fact.tag in LAST_TAGS:
            order = 1 + LAST_TAGS.index(fact.tag)
        yield LifeEvent(fact.label, fact.date, fact, fact.place, order=order)


def _family_events(person: Person, tree: FamilyTree) -> Iterator[LifeEvent]:
    def known(ids: list[str]) -> list[str]:
        return [i for i in ids if i in tree.persons and i != person.xref_id]

    def deaths(ids: list[str], words: dict[Sex, str], word: str) -> Iterator[LifeEvent]:
        for person_id in ids:
            relative = tree.persons[person_id]
            relation = words.get(relative.sex or Sex.U, word)
            if _lived_to_see(person, relative.death_date):
                death = _first(relative, GedcomTag.DEAT)
                yield LifeEvent(
                    f"Death of {relation}",
                    relative.death_date,
                    place=death.place if death else None,
                    relatives=[person_id],
                )

    for family_id in person.famc:
        yield from deaths(known(tree.families[family_id].parents), PARENT, "parent")

    for family_id in person.fams:
        family = tree.families[family_id]
        spouses, children = known(family.parents), known(family.children)
        yield from _couple_events(family, spouses)
        for child_id in children:
            child = tree.persons[child_id]
            if extract_year(child.birth_date) is not None:
                birth = _first(child, GedcomTag.BIRT)
                yield LifeEvent(
                    f"Birth of {child_word(child)}",
                    child.birth_date,
                    place=birth.place if birth else None,
                    relatives=[child_id],
                )
        yield from deaths(spouses, SPOUSE, "spouse")
        yield from deaths(children, CHILD, "child")


def _couple_events(family: Family, spouses: list[str]) -> Iterator[LifeEvent]:
    for fact in family.facts:
        if fact.is_visible and extract_year(fact.date) is not None:
            label = fact.label
            if spouses:
                label = COUPLE_LABELS.get(fact.tag, f"{label} with")
            yield LifeEvent(label, fact.date, fact, fact.place, spouses)


def _lived_to_see(person: Person, date: str | None) -> bool:
    year, birth = extract_year(date), extract_year(person.birth_date)
    death = extract_year(person.death_date)
    if year is None or birth is None or year < birth:
        return False
    if death is None:
        return year <= birth + LONG_LIFE
    # Within the year of death the order may not be known, so compare what is
    if year == death and 0 in (*sort_key(date), *sort_key(person.death_date)):
        return False
    return sort_key(date) < sort_key(person.death_date)


def _first(person: Person, tag: GedcomTag) -> Fact | None:
    return next((fact for fact in person.facts if fact.tag is tag), None)


def child_word(person: Person) -> str:
    """Return "son" or "daughter" if the file records which."""
    return CHILD.get(person.sex or Sex.U, "child")
