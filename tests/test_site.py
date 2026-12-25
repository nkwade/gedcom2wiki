import json
import os
import re
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest
from markupsafe import Markup, escape

from gedcom2wiki.cli import main
from gedcom2wiki.gedcom.model import FamilyTree
from gedcom2wiki.gedcom.parser import parse_text
from gedcom2wiki.site.builder import build_site
from gedcom2wiki.site.filters import file_name, initial, page_url, rich_text
from gedcom2wiki.site.graph import tree_data, tree_script
from gedcom2wiki.site.overview import highlights
from gedcom2wiki.site.prose import lead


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


# These pages read what follows the # themselves
SCRIPTED = ("tree.html", "related.html")


def broken_links(site: Path) -> list[tuple[str, str]]:
    broken = []
    pages = {path: Page(path) for path in site.rglob("*.html")}
    files = {path for path in site.rglob("*") if path.is_file()}
    for path, page in pages.items():
        for link in page.links:
            url = urlsplit(link)
            if url.scheme:
                continue
            linked = os.path.normpath(path.parent / unquote(url.path))
            target = Path(linked) if url.path else path
            found = target in files
            if found and url.fragment and target.name not in SCRIPTED:
                found = unquote(url.fragment) in pages[target].ids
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


def test_pages_load_nothing_from_other_servers(edge_site):
    for path in edge_site.rglob("*.html"):
        for tag, attrs in Page(path).tags:
            url = attrs.get("src") or (attrs.get("href") if tag == "link" else "")
            assert not urlsplit(url or "").netloc, (path, url)


WARNED = """0 HEAD
0 @I1@ INDI
1 NAME Ann /Lee/
1 SEX F
1 BIRT
2 DATE 1 MAY 1819
2 PLAC Paris, France
0 @I2@ INDI
1 NAME Bob /LEE/
1 BIRT
2 DATE 1700
1 DEAT
2 DATE 1650
0 @I3@ INDI
1 NAME Cy /Fox/
1 BIRT
2 DATE 1990
0 @F1@ FAM
1 WIFE @I1@
1 CHIL @I2@
"""


def read(site: Path, *page: str) -> str:
    return " ".join(site.joinpath(*page).read_text(encoding="utf-8").split())


def test_warnings_are_next_to_what_they_are_about(tmp_path):
    build_site(parse_text(WARNED), tmp_path)
    ann = read(tmp_path, "persons", "@I1@.html")
    status = ann[ann.index("<dt>Status</dt>") : ann.index("<dt>Sex</dt>")]
    assert "Alive" in status
    assert "Born in 1819, but has no death record" in status
    # Not about one event, so above the rows
    assert ann.index("Would have become a parent before") < ann.index("<dt>Born</dt>")

    bob = read(tmp_path, "persons", "@I2@.html")
    assert (
        "Died in 1650, before being born in 1700" in bob[bob.index("<dt>Died</dt>") :]
    )
    assert 'class="warning"' not in read(tmp_path, "persons", "@I3@.html")
    assert broken_links(tmp_path) == []


def test_no_warnings_without_the_report(tmp_path):
    build_site(parse_text(WARNED), tmp_path, include_report=False)
    page = read(tmp_path, "persons", "@I1@.html")
    assert "Alive" in page
    assert 'class="warning"' not in page


def test_surnames_ignore_case(tmp_path):
    build_site(parse_text(WARNED), tmp_path)
    assert sorted(p.name for p in (tmp_path / "surnames").iterdir()) == [
        "fox.html",
        "lee.html",
    ]
    page = read(tmp_path, "surnames", "lee.html")
    assert "Ann Lee" in page and "Bob LEE" in page


def test_citations_are_folded(tmp_path):
    tree = parse_text(
        "0 HEAD\n0 @I1@ INDI\n1 CENS\n2 DATE 1900\n2 SOUR @S1@\n3 DATA\n"
        "4 TEXT The whole page\n2 SOUR @S2@\n0 @S1@ SOUR\n1 TITL Census\n"
        "0 @S2@ SOUR\n1 TITL Letter"
    )
    build_site(tree, tmp_path)
    page = read(tmp_path, "persons", "@I1@.html")
    [folded] = re.findall(r'<details class="citation">.*?</details>', page)
    summary, details = folded.split("</summary>")
    assert "Census" in summary
    assert "The whole page" in details
    assert "Letter" in page  # has nothing to fold


def test_letters_can_be_collapsed(tmp_path):
    build_site(parse_text(WARNED), tmp_path)
    for name in ("persons", "families", "surnames", "places"):
        page = Page(tmp_path / f"{name}.html")
        groups = [a for tag, a in page.tags if tag == "details" and "letter" in str(a)]
        letters = [a for tag, a in page.tags if tag == "section"]
        assert len(groups) == len(letters) > 0
        assert all("open" in group for group in groups)  # also without JavaScript
        assert "toggle-all" in page.ids


def test_place_page_lists_events(tmp_path):
    build_site(parse_text(WARNED), tmp_path)
    page = read(tmp_path, "places", "paris-france.html")
    assert "Births" in page and "1 May 1819" in page and "Ann Lee" in page


def test_opening_paragraph(royal_tree):
    def name(person_id: str) -> Markup:
        return Markup(royal_tree.persons[person_id].display_name)

    text = lead(royal_tree.persons["@I1@"], royal_tree, name, Markup)
    assert text == (
        "<b>Victoria Hanover</b>, Queen of England, was born on 24 May 1819 in "
        "Kensington, Palace, London, England, the daughter of Edward Augustus Hanover "
        "and Victoria Mary Louisa. Victoria married Albert Augustus Charles on 10 "
        "February 1840 in Chapel Royal, St. James Palace, England, and they had nine "
        "children. Victoria died on 22 January 1901 in Osborne House, Isle of Wight, "
        "England, at the age of 81, and was buried in Royal Mausoleum, Frogmore, "
        "Berkshire, England."
    )


def test_opening_paragraph_escapes_names(edge_tree):
    text = lead(edge_tree.persons["@I1@"], edge_tree, escape, escape)
    assert "<script" not in text


def test_highlights(royal_tree):
    found = {item.label: item.person for item in highlights(royal_tree)}
    assert found["First in the file"] == "@I1@"
    assert royal_tree.persons[found["Earliest birth"]].name == "Charles Martel"
    assert highlights(FamilyTree()) == []


def test_empty_tree_still_builds(tmp_path):
    build_site(parse_text("0 HEAD\n0 TRLR"), tmp_path)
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
    # MyHeritage has links in its citations that only work on its own site
    assert "href" not in rich_text('<a href="../record-1/ann">Ann</a>')
    assert 'href="https://x.org"' in rich_text('<a href="https://x.org">Ann</a>')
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
    assert data["families"]["@F1@"][1:3] == [["@I1@"], ["@I2@"]]  # no missing people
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
