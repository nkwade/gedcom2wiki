"""Collect the places in a tree and find where they are on a map.

Places are looked up in a list that comes with the program, never online: where a family
lived is private.
"""

import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass, field

from gedcom2wiki.gazetteer import Finder, Location, simplify
from gedcom2wiki.gedcom.model import Fact, FamilyTree

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class PlaceEvent:
    fact: Fact
    persons: tuple[str, ...]
    family: str | None = None


@dataclass(slots=True, eq=False)
class Place:
    name: str
    slug: str = ""  # the name of its page
    events: list[PlaceEvent] = field(default_factory=list)
    location: Location | None = None


def slugs(names: dict[str, str]) -> dict[str, str]:
    """Return a page name for each key, all different even where case is ignored."""
    taken: set[str] = set()
    found = {}
    for key, name in sorted(names.items()):
        words = re.findall(r"[a-z0-9]+", simplify(name))
        base = "-".join(words)[:80].strip("-") or "other"
        slug, number = base, 2
        while slug in taken:
            slug, number = f"{base}-{number}", number + 1
        taken.add(slug)
        found[key] = slug
    return found


def place_key(name: str) -> str:
    """Return what makes two spellings the same place."""
    return " ".join(name.casefold().split())


def collect_places(tree: FamilyTree) -> dict[str, Place]:
    """Return every place that something happened at, by its key, with a location."""
    places: dict[str, Place] = {}

    def add(facts: Iterable[Fact], persons: tuple[str, ...], family: str | None):
        for fact in facts:
            if fact.place and fact.is_visible:
                place = places.setdefault(place_key(fact.place), Place(fact.place))
                place.events.append(PlaceEvent(fact, persons, family))
                place.location = place.location or _given_location(fact)

    for person_id, person in tree.persons.items():
        add(person.facts, (person_id,), None)
    for family_id, family in tree.families.items():
        spouses = tuple(i for i in family.parents if i in tree.persons)
        add(family.facts, spouses, family_id)

    names = {key: place.name for key, place in places.items()}
    for key, slug in slugs(names).items():
        places[key].slug = slug

    unknown = [place for place in places.values() if not place.location]
    if unknown:
        finder = Finder([place.name for place in unknown])
        for place in unknown:
            place.location = finder.find(place.name)
    found = sum(place.location is not None for place in places.values())
    log.info("Found %d of %d places for the map", found, len(places))
    return places


def _given_location(fact: Fact) -> Location | None:
    if not (coordinates := fact.coordinates):
        return None
    return Location(*coordinates)
