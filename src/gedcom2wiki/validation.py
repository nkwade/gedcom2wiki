"""Look for mistakes and gaps in a family tree."""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from gedcom2wiki.estimates import estimate_birth_years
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


# Mistakes, as opposed to gaps: people with one of these get a warning on their page
WARNINGS = (
    Category.CYCLE,
    Category.INVALID_DATE,
    Category.GENERATION_GAP,
    Category.LIFESPAN,
    Category.DUPLICATE,
)


@dataclass(frozen=True, slots=True)
class Issue:
    category: Category
    message: str = ""
    persons: tuple[str, ...] = ()
    families: tuple[str, ...] = ()
    event: str = ""  # "birth" or "death" if it is about one of those

    def is_about(self, *events: str) -> bool:
        return self.event in events


type Report = dict[Category, list[Issue]]


def validate(tree: FamilyTree) -> Report:
    """Return every issue found, grouped by category; empty categories are left out."""
    grouped: Report = {category: [] for category in Category}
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


def warnings_by_person(report: Report) -> dict[str, list[Issue]]:
    """Return the mistakes that each person is part of."""
    found: dict[str, list[Issue]] = defaultdict(list)
    for category in WARNINGS:
        for issue in report.get(category, ()):
            for person_id in issue.persons:
                found[person_id].append(issue)
    return dict(found)


def _cycles(tree: FamilyTree) -> Iterator[Issue]:
    done: set[str] = set()

    def visit(person_id: str, path: list[str]) -> Iterator[Issue]:
        if person_id in path:
            loop = tuple(path[path.index(person_id) :])
            yield Issue(Category.CYCLE, "Listed as their own ancestor", loop)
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
                message = f"The {role} {person_id} is not in the file"
                yield Issue(Category.BROKEN_LINK, message, families=(family_id,))


def _dates(tree: FamilyTree) -> Iterator[Issue]:
    this_year = date.today().year
    estimates = estimate_birth_years(tree)
    for person_id, person in tree.persons.items():

        def issue(
            category: Category, event: str, message: str, who: str = person_id
        ) -> Issue:
            return Issue(category, message, (who,), event=event)

        birth, death = extract_year(person.birth_date), extract_year(person.death_date)
        for event, year in (("birth", birth), ("death", death)):
            if year is not None and year > this_year:
                message = f"The {event} year, {year}, is in the future"
                yield issue(Category.INVALID_DATE, event, message)

        if birth is not None and death is not None:
            if death < birth:
                message = f"Died in {death}, before being born in {birth}"
                yield issue(Category.INVALID_DATE, "death", message)
            elif death - birth > MAX_LIFESPAN:
                message = f"Would have lived for {death - birth} years"
                yield issue(Category.LIFESPAN, "death", message)
        elif not person.is_deceased:
            estimate = birth or estimates.get(person_id, this_year)
            if this_year - estimate > MAX_LIFESPAN:
                message = (
                    f"Born in {birth}, but has no death record"
                    if birth
                    else "No death record, but the dates of relatives suggest a "
                    f"birth around {round(estimate, -1)}"
                )
                yield issue(Category.LIFESPAN, "death", message)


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
                    message = f"Would have become a parent {when}"
                    yield Issue(
                        Category.GENERATION_GAP, message, (parent_id,), (family_id,)
                    )


def _birth_year(tree: FamilyTree, person_id: str) -> int | None:
    person = tree.persons.get(person_id)
    return extract_year(person.birth_date) if person else None


def _duplicates(tree: FamilyTree) -> Iterator[Issue]:
    matches: dict[tuple[str, str | None, str | None], list[str]] = defaultdict(list)
    for person_id, person in tree.persons.items():
        # Without a date, all that two people share is a common name
        if person.name and (person.birth_date or person.death_date):
            key = (person.name, person.birth_date, person.death_date)
            matches[key].append(person_id)
    for ids in matches.values():
        if len(ids) > 1:
            message = "Same name, birth and death"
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
