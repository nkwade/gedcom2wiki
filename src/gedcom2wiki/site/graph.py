"""Export the tree as compact data for the search box and the tree view."""

import json

from gedcom2wiki.gedcom.model import FamilyTree
from gedcom2wiki.site.filters import years


def tree_data(tree: FamilyTree) -> dict:
    """Return every person and family once, referring to each other by ID.

    persons: ID -> [name, years, families as a child, families as a spouse]
    families: ID -> [name, parents, children]
    """

    def known(ids: list[str]) -> list[str]:
        return [i for i in ids if i in tree.persons]

    return {
        "start": next(iter(tree.persons), None),
        "persons": {
            i: [p.display_name, years(p), p.famc, p.fams]
            for i, p in tree.persons.items()
        },
        "families": {
            i: [f.name, known(f.parents), known(f.children)]
            for i, f in tree.families.items()
        },
    }


def tree_script(tree: FamilyTree) -> str:
    """Return the data as a script, as pages opened from disk cannot fetch JSON."""
    return (
        f"window.FAMILY_TREE = {json.dumps(tree_data(tree), separators=(',', ':'))};\n"
    )
