import json
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

from gedcom2wiki.cli import main
from gedcom2wiki.gedcom.parser import parse_text
from gedcom2wiki.site.builder import build_site
from gedcom2wiki.site.filters import file_name, initial, page_url, rich_text
from gedcom2wiki.site.graph import tree_data, tree_script


class Page(HTMLParser):
    """Collects what a page links to, and its tags."""

    def __init__(self, path: Path) -> None:
        super().__init__()
        self.path = path
        self.links: list[str] = []
        self.ids: set[str] = set()
        self.tags: list[tuple[str, dict[str, str | None]]] = []
        self.feed(path.read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        self.tags.append((tag, attributes))
        self.links += [v for k, v in attrs if k in ("href", "src") and v]
        if attributes.get("id"):
            self.ids.add(attributes["id"])


def broken_links(site: Path) -> list[tuple[str, str]]:
    broken = []
    for path in site.rglob("*.html"):
        page = Page(path)
        for link in page.links:
            url = urlsplit(link)
            if url.scheme:
                continue
            found = (path.parent / unquote(url.path)).is_file() if url.path else True
            if not url.path and url.fragment:
                found = url.fragment in page.ids
            if not found:
                broken.append((path.name, link))
    return broken


@pytest.fixture
def edge_site(edge_tree, tmp_path) -> Path:
    build_site(edge_tree, tmp_path)
    return tmp_path


def test_royal_site(royal_tree, tmp_path):
    build_site(royal_tree, tmp_path)
    assert len(list((tmp_path / "persons").iterdir())) == 3010
    assert len(list((tmp_path / "families").iterdir())) == 1422
    assert (tmp_path / "persons" / "@I1@.html").exists()  # published links rely on it
    assert broken_links(tmp_path) == []


def test_edge_site_links(edge_site):
    assert broken_links(edge_site) == []


def test_names_are_escaped(edge_site):
    for path in edge_site.rglob("*.html"):
        scripts = [attrs for tag, attrs in Page(path).tags if tag == "script"]
        assert all(attrs.get("src") for attrs in scripts), path


def test_note_html_is_sanitized():
    note = rich_text(
        "&lt;p&gt;A &lt;b&gt;b&lt;/b&gt;&lt;img src=x onerror=y&gt;&lt;/p&gt;"
    )
    assert note == '<div class="note"><p>A <b>b</b></p></div>'
    assert "javascript" not in rich_text('<a href="javascript:x">y</a>')
    assert "&lt;ann@example.com&gt;" in rich_text("Ann <ann@example.com>\nnext line")


def test_source_page_lists_citations(edge_site):
    page = (edge_site / "sources" / "@S1@.html").read_text(encoding="utf-8")
    assert "Parish &lt;Register&gt;" in page
    assert "../persons/@I1@.html" in page


def test_photos_and_biography(tmp_path):
    tree = parse_text(
        "0 HEAD\n0 @I1@ INDI\n1 NAME Ann\n"
        "1 OBJE\n2 FORM jpg\n2 FILE http://x/1\n1 OBJE\n2 FORM jpg\n2 FILE http://x/2"
    )
    build_site(
        tree,
        tmp_path,
        photos={"http://x/1": "one.jpg"},
        biographer=lambda person: f"The <life> of {person.name}",
    )
    page = (tmp_path / "persons" / "@I1@.html").read_text(encoding="utf-8")
    assert "../assets/one.jpg" in page
    assert "http://x/2" not in page
    assert "The &lt;life&gt; of Ann" in page


def test_report_can_be_left_out(edge_tree, tmp_path):
    build_site(edge_tree, tmp_path, include_report=False)
    assert not (tmp_path / "validation.html").exists()
    assert broken_links(tmp_path) == []


def test_tree_data_has_everyone_once(royal_tree, edge_tree):
    data = tree_data(royal_tree)
    assert len(data["persons"]) == 3010
    assert len(data["families"]) == 1422
    assert len(tree_script(royal_tree)) < 500_000

    data = tree_data(edge_tree)
    assert data["families"]["@F1@"][1:] == [["@I1@"], ["@I2@"]]  # no missing people
    script = tree_script(edge_tree)
    assert json.loads(script.removeprefix("window.FAMILY_TREE = ").rstrip(";\n")) == (
        json.loads(json.dumps(data))
    )


def test_urls_are_safe():
    assert page_url("persons", "@I1@") == "persons/@I1@.html"
    assert file_name("@../é@") == "@..-2f--e9-@.html"


def test_initial():
    assert [initial(n) for n in ("Émile", "o'Hara", "(Ann)", "9", "@I1@", "")] == [
        *("E", "O", "A", "#", "#", "#")
    ]


def test_cli(tmp_path, capsys):
    fixture = Path(__file__).parent / "fixtures" / "edge_cases.ged"
    main([str(fixture), "-o", str(tmp_path / "a" / "b"), "--no-photos"])
    assert (tmp_path / "a" / "b" / "index.html").as_uri() in capsys.readouterr().out

    empty = tmp_path / "empty.ged"
    empty.touch()
    with pytest.raises(SystemExit, match="No GEDCOM records"):
        main([str(empty)])
    with pytest.raises(SystemExit, match="Could not read"):
        main([str(tmp_path / "missing.ged")])
