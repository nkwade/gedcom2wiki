import functools
from pathlib import Path

import pytest

from gedcom2wiki import gazetteer
from gedcom2wiki.gedcom.model import FamilyTree
from gedcom2wiki.gedcom.parser import parse

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="session", autouse=True)
def gazetteer_rows():
    """Read the gazetteer once: a build needs it only once, but the tests build often."""
    rows = functools.cache(lambda read=gazetteer._rows: list(read()))
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(gazetteer, "_rows", rows)
        yield


@pytest.fixture
def edge_tree() -> FamilyTree:
    """A small tree with broken links, odd values and an ancestor cycle."""
    return parse(ROOT / "tests" / "fixtures" / "edge_cases.ged")


@pytest.fixture(scope="session")
def royal_tree() -> FamilyTree:
    return parse(ROOT / "examples" / "royal92.ged")
