"""Export the tree as compact data for the scripts: search, tree, map and relationships."""

import json
from collections import Counter

from gedcom2wiki.gedcom.dates import extract_year
from gedcom2wiki.gedcom.model import Family, FamilyTree
from gedcom2wiki.gedcom.tags import GedcomTag
from gedcom2wiki.places import Place
from gedcom2wiki.site.filters import years

# The kinds of event the map can be filtered by, in the order they are exported
MAP_EVENTS = {
    GedcomTag.BIRT: 0,
    GedcomTag.CHR: 0,
    GedcomTag.BAPM: 0,
    GedcomTag.MARR: 1,
    GedcomTag.DEAT: 2,
    GedcomTag.BURI: 3,
    GedcomTag.CREM: 3,
}
OTHER = 4


def tree_data(
    tree: FamilyTree,
    surnames: list[tuple[str, str, int]] | None = None,
    places: list[Place] | None = None,
) -> dict:
    """Return every person and family once, referring to each other by ID.

    persons: ID -> [name, years, families as a child, families as a spouse, sex, title]
    families: ID -> [name, parents, children, year of marriage]
    surnames: [name, page, number of people]
    places: [name, page, position, events of each kind], where position is
        [latitude, longitude, whether it is approximate] or null
    """

    def known(ids: list[str]) -> list[str]:
        return [i for i in ids if i in tree.persons]

    return {
        "start": next(iter(tree.persons), None),
        "persons": {
            i: [
                *(p.display_name, years(p), p.famc, p.fams),
                *(p.sex.name if p.sex else "", p.title or ""),
            ]
            for i, p in tree.persons.items()
        },
        "families": {
            i: [f.name, known(f.parents), known(f.children), _marriage_year(f)]
            for i, f in tree.families.items()
        },
        "surnames": surnames or [],
        "places": [
            [place.name, place.slug, _position(place), event_counts(place)]
            for place in places or []
        ],
    }


def _marriage_year(family: Family) -> int | None:
    marriage = family.first(GedcomTag.MARR)
    return extract_year(marriage.date) if marriage else None


def _position(place: Place) -> list | None:
    if not (location := place.location):
        return None
    return [location.lat, location.lon, int(location.approximate)]


def event_counts(place: Place) -> list[int]:
    """Return the number of births, marriages, deaths, burials and other events."""
    counts = Counter(MAP_EVENTS.get(event.fact.tag, OTHER) for event in place.events)
    return [counts[kind] for kind in range(OTHER + 1)]


def tree_script(
    tree: FamilyTree,
    surnames: list[tuple[str, str, int]] | None = None,
    places: list[Place] | None = None,
) -> str:
    """Return the data as a script, as pages opened from disk cannot fetch JSON."""
    data = json.dumps(tree_data(tree, surnames, places), separators=(",", ":"))
    return f"window.FAMILY_TREE = {data};\n"
