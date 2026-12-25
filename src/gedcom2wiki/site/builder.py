"""Write the static website for a family tree."""

import logging
import shutil
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from importlib.resources import as_file, files
from itertools import groupby
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined

from gedcom2wiki.gedcom.dates import extract_year
from gedcom2wiki.gedcom.model import Fact, FamilyTree, Person
from gedcom2wiki.gedcom.tags import GedcomTag
from gedcom2wiki.site import filters
from gedcom2wiki.site.graph import tree_script
from gedcom2wiki.timeline import LifePeriod, life_periods
from gedcom2wiki.validation import validate

log = logging.getLogger(__name__)

ASSETS = "assets"  # downloaded photos
STATIC = "static"  # the site's own styles and scripts
CITED_EVENTS = (GedcomTag.BIRT, GedcomTag.DEAT, GedcomTag.MARR)

type Biographer = Callable[[Person], str | None]


def build_site(
    tree: FamilyTree,
    output: Path,
    *,
    photos: Mapping[str, str] | None = None,
    biographer: Biographer | None = None,
    include_report: bool = True,
) -> Path:
    """Write every page into output and return the path of the index page.

    photos gives the file name in the assets folder for each photo URL.
    """
    SiteBuilder(tree, output, photos or {}, biographer, include_report).build()
    return output / "index.html"


class SiteBuilder:
    def __init__(
        self,
        tree: FamilyTree,
        output: Path,
        photos: Mapping[str, str],
        biographer: Biographer | None,
        include_report: bool,
    ) -> None:
        self.tree = tree
        self.output = output
        self.photos = photos
        self.biographer = biographer
        self.include_report = include_report
        self.env = Environment(
            loader=PackageLoader("gedcom2wiki.site"),
            autoescape=True,
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.env.filters.update(
            years=filters.years,
            rich_text=filters.rich_text,
            label=filters.fact_label,
            known=lambda ids: [i for i in ids if i in tree.persons],
        )

    def build(self) -> None:
        self.output.mkdir(parents=True, exist_ok=True)
        with as_file(files("gedcom2wiki.site") / "static") as static:
            shutil.copytree(static, self.output / STATIC, dirs_exist_ok=True)
        data = self.output / STATIC / "data.js"
        data.write_text(tree_script(self.tree), encoding="utf-8")

        self._write_overview_pages()
        self._write_person_pages()
        for family_id, family in self.tree.families.items():
            url = filters.page_url("families", family_id)
            self._write(url, "family", family=family)
        citations = self._citations()
        for source_id, source in self.tree.sources.items():
            url = filters.page_url("sources", source_id)
            self._write(url, "source", source=source, cited_by=citations[source_id])

    def _write(self, url: str, template: str, **context: object) -> None:
        path = self.output / url
        path.parent.mkdir(exist_ok=True)
        root = "../" * url.count("/")
        page = self.env.get_template(f"{template}.html.j2").render(
            root=root,
            tree=self.tree,
            page_url=filters.page_url,
            include_report=self.include_report,
            **context,
        )
        path.write_text(page, encoding="utf-8")

    def _write_overview_pages(self) -> None:
        tree = self.tree
        birth_years = [extract_year(p.birth_date) for p in tree.persons.values()]
        self._write(
            "index.html", "index", first_year=min(filter(None, birth_years), default=0)
        )
        self._write("tree.html", "tree")

        persons = sorted(tree.persons.items(), key=lambda item: item[1].sort_key)
        self._write_list(
            "persons",
            "People",
            [(i, p.display_name, filters.years(p), p.sort_key[0]) for i, p in persons],
        )
        families = sorted(
            tree.families.items(), key=lambda item: item[1].name.casefold()
        )
        self._write_list("families", "Families", [(i, f.name) for i, f in families])
        if tree.sources:
            sources = sorted(
                tree.sources.items(), key=lambda item: item[1].display_name.casefold()
            )
            self._write_list(
                "sources", "Sources", [(i, s.display_name) for i, s in sources]
            )
        if self.include_report:
            self._write("validation.html", "report", report=validate(tree))

    def _write_list(
        self, folder: str, title: str, rows: Iterable[tuple[str, ...]]
    ) -> None:
        """Write a list page from sorted rows of (ID, name[, detail, sorted by])."""
        letters: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
        for letter, group in groupby(rows, lambda row: filters.initial(row[-1])):
            for xref_id, name, *rest in group:
                letters[letter].append((xref_id, name, rest[0] if rest else ""))
        self._write(
            f"{folder}.html",
            "list",
            folder=folder,
            title=title,
            letters=dict(sorted(letters.items())),
        )

    def _write_person_pages(self) -> None:
        for person_id, person in self.tree.persons.items():
            photos = [self.photos[u] for u in person.photo_urls if u in self.photos]
            uncited = [
                fact
                for fact in person.facts
                if fact.tag in CITED_EVENTS and not fact.find(GedcomTag.SOUR)
            ]
            self._write(
                filters.page_url("persons", person_id),
                "person",
                person=person,
                birth=_first(person, GedcomTag.BIRT),
                death=_first(person, GedcomTag.DEAT),
                periods=_visible_periods(person),
                photos=[f"{ASSETS}/{name}" for name in photos],
                biography=self.biographer(person) if self.biographer else None,
                uncited=uncited,
            )

    def _citations(self) -> dict[str, list[tuple[str, str, str]]]:
        """Return the (folder, ID, name) of the records that cite each source."""
        cited: dict[str, dict[tuple[str, str, str], None]] = defaultdict(dict)

        def collect(facts: list[Fact], record: tuple[str, str, str]) -> None:
            for fact in facts:
                if fact.tag is GedcomTag.SOUR:
                    cited[fact.value][record] = None
                collect(fact.sub_facts, record)

        for person_id, person in self.tree.persons.items():
            collect(person.facts, ("persons", person_id, person.display_name))
        for family_id, family in self.tree.families.items():
            collect(family.facts, ("families", family_id, f"Family of {family.name}"))
        return defaultdict(list, {i: list(records) for i, records in cited.items()})


def _first(person: Person, tag: GedcomTag) -> Fact | None:
    return next((fact for fact in person.facts if fact.tag is tag), None)


def _visible_periods(person: Person) -> list[LifePeriod]:
    """Return the periods without facts that only repeat the name and sex shown above."""

    def adds_nothing(fact: Fact) -> bool:
        repeated = fact.tag is GedcomTag.SEX or (
            fact.tag is GedcomTag.NAME and fact.value == person.name
        )
        return repeated and not any(sub.is_visible for sub in fact.sub_facts)

    periods = life_periods(person)
    for period in periods:
        period.facts = [fact for fact in period.facts if not adds_nothing(fact)]
    return [period for period in periods if period.facts]
