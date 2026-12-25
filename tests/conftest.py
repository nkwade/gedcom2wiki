from pathlib import Path

import pytest

from gedcom2wiki.gedcom.model import FamilyTree
from gedcom2wiki.gedcom.parser import parse

ROOT = Path(__file__).parent.parent


@pytest.fixture
def edge_tree() -> FamilyTree:
    """A small tree with broken links, odd values and an ancestor cycle."""
    return parse(ROOT / "tests" / "fixtures" / "edge_cases.ged")


@pytest.fixture(scope="session")
def royal_tree() -> FamilyTree:
    return parse(ROOT / "examples" / "royal92.ged")
