"""Collect the places in a tree and find where they are on a map.

Places are looked up in a list that comes with the program, never online: where a family
lived is private.
"""

import logging
import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field

from gedcom2wiki.gazetteer import Finder, Location, simplify
from gedcom2wiki.gedcom.model import Fact, FamilyTree
from gedcom2wiki.gedcom.tags import GedcomTag

log = logging.getLogger(__name__)

# The headings on a place's page, and the events below each
EVENT_SECTIONS = {
    "Births": (GedcomTag.BIRT,),
    "Christenings": (GedcomTag.CHR, GedcomTag.BAPM, GedcomTag.CHRA),
    "Marriages": (GedcomTag.MARR,),
    "Deaths": (GedcomTag.DEAT,),
    "Burials": (GedcomTag.BURI, GedcomTag.CREM),
}
OTHER_EVENTS = "Other events"
SECTION_OF = {tag: title for title, tags in EVENT_SECTIONS.items() for tag in tags}
# What the map can be filtered by, and the sections that each filter shows
MAP_FILTERS = {
    "Births": ("Births", "Christenings"),
    "Marriages": ("Marriages",),
    "Deaths": ("Deaths",),
    "Burials": ("Burials",),
    "Other": (OTHER_EVENTS,),
}


@dataclass(frozen=True, slots=True)
class PlaceEvent:
    fact: Fact
    persons: tuple[str, ...]
    family: str | None = None

    @property
    def section(self) -> str:
        return SECTION_OF.get(self.fact.tag, OTHER_EVENTS)


@dataclass(slots=True, eq=False)
class Place:
    name: str
    slug: str = ""  # the name of its page
    events: list[PlaceEvent] = field(default_factory=list)
    location: Location | None = None

    def filter_counts(self) -> list[int]:
        """Return the number of events that each of the map's filters shows."""
        counts = Counter(event.section for event in self.events)
        return [sum(counts[s] for s in sections) for sections in MAP_FILTERS.values()]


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
        add(family.facts, tuple(tree.known(family.parents)), family_id)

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
