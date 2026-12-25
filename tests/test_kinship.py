import json
import os
from pathlib import Path

import pytest

from gedcom2wiki.site.graph import tree_data

nodejs = pytest.importorskip("nodejs_wheel")

TESTS = Path(__file__).parent
KINSHIP = TESTS.parent / "src/gedcom2wiki/site/static/kinship.js"


def test_kinship_logic():
    result = nodejs.node(
        ["--test", str(TESTS / "kinship.test.js")],
        return_completed_process=True,
        capture_output=True,
        text=True,
        env={**os.environ, "NO_COLOR": "1"},
    )
    assert result.returncode == 0, result.stdout


def test_known_royal_relationships(royal_tree, tmp_path):
    data = tmp_path / "tree.json"
    data.write_text(json.dumps(tree_data(royal_tree)))
    ids = {person.name: i for i, person in reversed(royal_tree.persons.items())}
    elizabeth = ids["Elizabeth II Alexandra Mary Windsor"]
    pairs = [
        (elizabeth, ids["Philip Mountbatten"]),
        (elizabeth, ids["Victoria Hanover"]),
        (elizabeth, ids["Margaret Rose Windsor"]),
    ]
    script = f"""
        const kinship = require({json.dumps(str(KINSHIP))});
        const tree = require({json.dumps(str(data))});
        const found = {json.dumps(pairs)}.map(([a, b]) => kinship.relate(tree, a, b));
        console.log(JSON.stringify(found.map((r) => [r.spouse ?? "", r.blood.map((b) => b.label)])));
    """
    result = nodejs.node(
        ["-e", script], return_completed_process=True, capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    philip, victoria, margaret = json.loads(result.stdout)
    assert philip[0] == "husband"
    assert philip[1][:2] == ["second cousin once removed", "third cousin"]
    assert victoria == ["", ["great-great-grandmother"]]
    assert margaret[1][0] == "sister"
