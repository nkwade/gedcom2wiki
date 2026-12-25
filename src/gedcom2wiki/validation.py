"""Look for mistakes and gaps in a family tree."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from gedcom2wiki.gedcom.dates import extract_year
from gedcom2wiki.gedcom.model import FamilyTree, Person

MAX_LIFESPAN = 120
MIN_PARENT_AGE = 12


class Category(StrEnum):
    """Kinds of issue, in the order they are reported."""

    CYCLE = "Cyclical Relationships"
    BROKEN_LINK = "Broken Links"
    INVALID_DATE = "Invalid Dates"
    GENERATION_GAP = "Inconsistent Generational Gaps"
    LIFESPAN = "Unusual Lifespans"
    DUPLICATE = "Possible Duplicates"
    UNLINKED = "Unlinked Individuals"
    NO_NAME = "Missing Full Name"
    NO_BIRTH = "Missing Birth Date"
    NO_DEATH = "Missing Death Date"


@dataclass(frozen=True, slots=True)
class Issue:
    category: Category
    message: str = ""
    persons: tuple[str, ...] = ()
    families: tuple[str, ...] = ()


def validate(tree: FamilyTree) -> dict[Category, list[Issue]]:
    """Return every issue found, grouped by category; empty categories are left out."""
    grouped: dict[Category, list[Issue]] = {category: [] for category in Category}
    checks = (
        _cycles,
        _broken_links,
        _dates,
        _generation_gaps,
        _duplicates,
        _unlinked,
        _missing_facts,
    )
    for check in checks:
        for issue in check(tree):
            grouped[issue.category].append(issue)
    return {category: issues for category, issues in grouped.items() if issues}


def _cycles(tree: FamilyTree) -> Iterator[Issue]:
    done: set[str] = set()

    def visit(person_id: str, path: list[str]) -> Iterator[Issue]:
        if person_id in path:
            loop = tuple(path[path.index(person_id) :])
            yield Issue(Category.CYCLE, "are their own ancestors", loop)
            return
        if person_id in done or person_id not in tree.persons:
            return
        for family_id in tree.persons[person_id].famc:
            for parent_id in tree.families[family_id].parents:
                yield from visit(parent_id, [*path, person_id])
        done.add(person_id)

    for person_id in tree.persons:
        yield from visit(person_id, [])


def _broken_links(tree: FamilyTree) -> Iterator[Issue]:
    for family_id, family in tree.families.items():
        members = [("husband", family.husb), ("wife", family.wife)]
        members += [("child", child) for child in family.children]
        for role, person_id in members:
            if person_id and person_id not in tree.persons:
                message = f"refers to a {role} who is not in the file ({person_id})"
                yield Issue(Category.BROKEN_LINK, message, families=(family_id,))


def _dates(tree: FamilyTree) -> Iterator[Issue]:
    this_year = date.today().year
    for person_id, person in tree.persons.items():
        birth, death = extract_year(person.birth_date), extract_year(person.death_date)
        for event, year in (("birth", birth), ("death", death)):
            if year is not None and year > this_year:
                message = f"has a {event} year in the future ({year})"
                yield Issue(Category.INVALID_DATE, message, (person_id,))
        if birth is None:
            continue
        if death is not None and death - birth > MAX_LIFESPAN:
            message = f"lived an implausible {death - birth} years"
            yield Issue(Category.LIFESPAN, message, (person_id,))
        elif not person.is_deceased and this_year - birth > MAX_LIFESPAN:
            message = f"was born in {birth} but has no death record"
            yield Issue(Category.LIFESPAN, message, (person_id,))


def _generation_gaps(tree: FamilyTree) -> Iterator[Issue]:
    for family_id, family in tree.families.items():
        for parent_id in family.parents:
            parent_birth = _birth_year(tree, parent_id)
            for child_id in family.children:
                child_birth = _birth_year(tree, child_id)
                if parent_birth is None or child_birth is None:
                    continue
                age = child_birth - parent_birth
                if age < MIN_PARENT_AGE:
                    when = f"at age {age}" if age >= 0 else "before being born"
                    message = f"would have become a parent {when}"
                    yield Issue(
                        Category.GENERATION_GAP, message, (parent_id,), (family_id,)
                    )


def _birth_year(tree: FamilyTree, person_id: str) -> int | None:
    person = tree.persons.get(person_id)
    return extract_year(person.birth_date) if person else None


def _duplicates(tree: FamilyTree) -> Iterator[Issue]:
    matches: dict[tuple[str, str | None, str], list[str]] = defaultdict(list)
    for person_id, person in tree.persons.items():
        if person.name:
            matches[person.name, person.birth_date, person.death].append(person_id)
    for ids in matches.values():
        if len(ids) > 1:
            message = "have the same name, birth and death"
            yield Issue(Category.DUPLICATE, message, tuple(ids))


def _unlinked(tree: FamilyTree) -> Iterator[Issue]:
    for person_id, person in tree.persons.items():
        if not person.famc and not person.fams:
            yield Issue(Category.UNLINKED, persons=(person_id,))


def _missing_facts(tree: FamilyTree) -> Iterator[Issue]:
    def missing(person: Person) -> Iterator[Category]:
        if len((person.name or "").split()) < 2:
            yield Category.NO_NAME
        if not person.birth_date:
            yield Category.NO_BIRTH
        if person.is_deceased and not person.death_date:
            yield Category.NO_DEATH

    for person_id, person in sorted(
        tree.persons.items(), key=lambda item: item[1].sort_key
    ):
        for category in missing(person):
            yield Issue(category, persons=(person_id,))
