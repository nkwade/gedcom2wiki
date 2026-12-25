"""Group a person's facts into the periods of their life."""

from collections.abc import Collection
from dataclasses import dataclass, field
from datetime import date

from gedcom2wiki.gedcom.dates import extract_year
from gedcom2wiki.gedcom.model import Fact, Person
from gedcom2wiki.gedcom.tags import GedcomTag

ADULT_AGE = 18
SENIOR_AGE = 65

# Links and bookkeeping that mean nothing to a reader
HIDDEN_TAGS = (GedcomTag.OBJE, GedcomTag.RIN, GedcomTag.FAMC, GedcomTag.FAMS)


@dataclass(slots=True)
class LifePeriod:
    title: str
    years: tuple[int, int] | None = None
    facts: list[Fact] = field(default_factory=list)


def is_visible(fact: Fact) -> bool:
    return fact.tag not in HIDDEN_TAGS and not fact.tag.name.startswith("_")


def life_periods(person: Person, skip: Collection[GedcomTag] = ()) -> list[LifePeriod]:
    """Return the non-empty periods of a person's life, earliest first.

    Facts without a usable date, or for people without a birth year, go in "Other Facts".
    """
    other = LifePeriod("Other Facts")
    periods: list[LifePeriod] = []
    birth_year = extract_year(person.birth_date)
    if birth_year is not None:
        adult, senior = birth_year + ADULT_AGE, birth_year + SENIOR_AGE
        last_year = extract_year(person.death_date) or date.today().year
        periods = [
            LifePeriod("Early Life", (birth_year, adult)),
            LifePeriod("Mid Life", (adult + 1, senior)),
            LifePeriod("Late Life", (senior + 1, last_year)),
        ]

    for fact in person.facts:
        if fact.tag in skip or not is_visible(fact):
            continue
        year = extract_year(fact.date)
        target = other
        if year is not None:
            target = next((p for p in periods if p.years and year <= p.years[1]), other)
        target.facts.append(fact)

    return [p for p in (*periods, other) if p.facts]
