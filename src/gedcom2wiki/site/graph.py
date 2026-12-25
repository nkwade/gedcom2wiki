"""Export the tree as compact data for the scripts: search, tree, map and relationships."""

import json

from gedcom2wiki.gedcom.model import FamilyTree
from gedcom2wiki.places import Place
from gedcom2wiki.site.filters import years


def tree_data(
    tree: FamilyTree,
    surnames: list[tuple[str, str, int]] | None = None,
    places: list[Place] | None = None,
) -> dict:
    """Return every person and family once, referring to each other by ID.

    persons: ID -> [name, years, families as a child, families as a spouse, sex, title]
    families: ID -> [name, parents, children, year of marriage]
    surnames: [name, page, number of people]
    places: [name, page, position, events for each of MAP_FILTERS], where position is
        [latitude, longitude, whether it is approximate] or null
    """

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
            i: [f.name, tree.known(f.parents), tree.known(f.children), f.marriage_year]
            for i, f in tree.families.items()
        },
        "surnames": surnames or [],
        "places": [
            [place.name, place.slug, _position(place), place.filter_counts()]
            for place in places or []
        ],
    }


def _position(place: Place) -> list | None:
    if not (location := place.location):
        return None
    return [location.lat, location.lon, int(location.approximate)]


def tree_script(
    tree: FamilyTree,
    surnames: list[tuple[str, str, int]] | None = None,
    places: list[Place] | None = None,
) -> str:
    """Return the data as a script, as pages opened from disk cannot fetch JSON."""
    data = json.dumps(tree_data(tree, surnames, places), separators=(",", ":"))
    return f"window.FAMILY_TREE = {data};\n"
