"""Write the static website for a family tree."""

import logging
import shutil
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from importlib.resources import as_file, files
from itertools import groupby
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined
from markupsafe import Markup

from gedcom2wiki.gedcom.dates import (
    age_between,
    extract_year,
    format_date,
    sort_key,
)
from gedcom2wiki.gedcom.model import Fact, FamilyTree, Person
from gedcom2wiki.gedcom.tags import GedcomTag
from gedcom2wiki.places import Place, collect_places, place_key, slugs
from gedcom2wiki.site import filters, overview, prose
from gedcom2wiki.site.graph import event_counts, tree_script
from gedcom2wiki.timeline import life_events
from gedcom2wiki.validation import Report, validate, warnings_by_person

log = logging.getLogger(__name__)

ASSETS = "assets"  # downloaded photos
STATIC = "static"  # the site's own styles and scripts
CITED_EVENTS = (GedcomTag.BIRT, GedcomTag.DEAT)
TOP = 16  # surnames and places on the home page

# The headings on a place's page, and the events below each
PLACE_SECTIONS = {
    "Births": (GedcomTag.BIRT,),
    "Christenings": (GedcomTag.CHR, GedcomTag.BAPM, GedcomTag.CHRA),
    "Marriages": (GedcomTag.MARR,),
    "Deaths": (GedcomTag.DEAT,),
    "Burials": (GedcomTag.BURI, GedcomTag.CREM),
}
OTHER_EVENTS = "Other events"

type Biographer = Callable[[Person], str | None]


@dataclass(slots=True)
class Surname:
    name: str
    slug: str
    persons: list[str]


@dataclass(slots=True)
class Row:
    """A line on a list page."""

    url: str
    name: str | Markup
    detail: str = ""
    sorted_by: str = ""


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
        self.places = collect_places(tree)
        self.surnames = _surnames(tree)
        self.report: Report = validate(tree) if include_report else {}
        self.warnings = warnings_by_person(self.report)
        # Where each issue is on the report page, so that warnings can link to it
        issues = (issue for group in self.report.values() for issue in group)
        self.issue_ids = {id(issue): f"issue-{n}" for n, issue in enumerate(issues, 1)}

        self.env = Environment(
            loader=PackageLoader("gedcom2wiki.site"),
            autoescape=True,
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.env.filters.update(
            years=filters.years,
            date=format_date,
            rich_text=filters.rich_text,
            marked_surname=filters.marked_surname,
            slug=filters.slug,
            known=lambda ids: [i for i in ids if i in tree.persons],
            person_name=lambda i: tree.persons[i].display_name,
            commas=lambda number: f"{number:,}",
        )
        self.common: dict[str, object] = dict(
            tree=tree,
            tag=GedcomTag,
            page_url=filters.page_url,
            place_url=self._place_url,
            surname_url=self._surname_url,
            issue_id=lambda issue: self.issue_ids[id(issue)],
            include_report=include_report,
        )

    def build(self) -> None:
        self.output.mkdir(parents=True, exist_ok=True)
        with as_file(files("gedcom2wiki.site") / "static") as static:
            shutil.copytree(static, self.output / STATIC, dirs_exist_ok=True)
        surnames = [(s.name, s.slug, len(s.persons)) for s in self.surnames.values()]
        data = tree_script(self.tree, surnames, list(self.places.values()))
        (self.output / STATIC / "data.js").write_text(data, encoding="utf-8")
        days = overview.days_script(self.tree)
        (self.output / STATIC / "days.js").write_text(days, encoding="utf-8")

        self._write_overview_pages()
        self._write_list_pages()
        for person_id, person in self.tree.persons.items():
            self._write_person(person_id, person)
        for family_id, family in self.tree.families.items():
            url = filters.page_url("families", family_id)
            self._write(url, "family", family=family)
        for surname in self.surnames.values():
            self._write_surname(surname)
        for place in self.places.values():
            self._write_place(place)
        citations = self._citations()
        for source_id, source in self.tree.sources.items():
            url = filters.page_url("sources", source_id)
            self._write(url, "source", source=source, cited_by=citations[source_id])

    def _write(self, url: str, template: str, **context: object) -> None:
        path = self.output / url
        path.parent.mkdir(exist_ok=True)
        root = "../" * url.count("/")
        page = self.env.get_template(f"{template}.html.j2").render(
            root=root, **self.common, **context
        )
        path.write_text(page, encoding="utf-8")

    def _place_url(self, name: str) -> str:
        return f"places/{self.places[place_key(name)].slug}.html"

    def _surname_url(self, name: str) -> str:
        return f"surnames/{self.surnames[name.casefold()].slug}.html"

    # Overview pages

    def _write_overview_pages(self) -> None:
        by_size = sorted(self.surnames.values(), key=lambda s: -len(s.persons))
        by_events = sorted(self.places.values(), key=lambda p: -len(p.events))
        birth_years = [extract_year(p.birth_date) for p in self.tree.persons.values()]
        years = [year for year in birth_years if year]
        self._write(
            "index.html",
            "index",
            years=(min(years), max(years)) if years else None,
            highlights=overview.highlights(self.tree),
            surname_count=len(self.surnames),
            place_count=len(self.places),
            surnames=by_size[:TOP],
            places=by_events[:TOP],
        )
        self._write("tree.html", "tree")
        self._write("related.html", "related")
        if self.include_report:
            self._write("validation.html", "report", report=self.report)

    def _write_list_pages(self) -> None:
        tree = self.tree
        persons = sorted(tree.persons.items(), key=lambda item: item[1].sort_key)
        self._write_list(
            "persons",
            "People",
            [
                Row(
                    filters.page_url("persons", i),
                    filters.marked_surname(p),
                    filters.years(p),
                    p.sort_key[0],
                )
                for i, p in persons
            ],
        )
        families = sorted(tree.families.items(), key=lambda f: f[1].name.casefold())
        self._write_list(
            "families",
            "Families",
            [
                Row(filters.page_url("families", i), f.name, _married(f.facts))
                for i, f in families
            ],
        )
        self._write_list(
            "surnames",
            "Surnames",
            [
                Row(f"surnames/{s.slug}.html", s.name, f"{len(s.persons):,}")
                for _, s in sorted(self.surnames.items())
            ],
        )
        places = sorted(self.places.values(), key=lambda p: place_key(p.name))
        self._write_list(
            "places",
            "Places",
            [
                Row(f"places/{p.slug}.html", p.name, f"{len(p.events):,}")
                for p in places
            ],
            template="places",
            not_found=[p for p in places if p.location is None],
            kinds=[
                any(counts) for counts in zip(*map(event_counts, places), strict=True)
            ],
        )
        if tree.sources:
            sources = sorted(
                tree.sources.items(), key=lambda s: s[1].display_name.casefold()
            )
            self._write_list(
                "sources",
                "Sources",
                [
                    Row(filters.page_url("sources", i), s.display_name)
                    for i, s in sources
                ],
            )

    def _write_list(
        self,
        name: str,
        title: str,
        rows: Iterable[Row],
        template: str = "list",
        **context: object,
    ) -> None:
        """Write a list page from sorted rows."""
        letters: dict[str, list[Row]] = defaultdict(list)
        for letter, group in groupby(
            rows, lambda row: filters.initial(row.sorted_by or str(row.name))
        ):
            letters[letter] += group
        self._write(
            f"{name}.html",
            template,
            title=title,
            letters=dict(sorted(letters.items(), key=lambda i: (i[0] == "#", i[0]))),
            **context,
        )

    # Pages of a record

    def _write_person(self, person_id: str, person: Person) -> None:
        photos = [self.photos[u] for u in person.photo_urls if u in self.photos]
        warnings = self.warnings.get(person_id, [])

        def link(url: str, text: str) -> Markup:
            return Markup('<a href="../{}">{}</a>').format(url, text)

        def person_link(other: str) -> Markup:
            name = self.tree.persons[other].display_name
            return link(filters.page_url("persons", other), name)

        def place_link(name: str) -> Markup:
            url = self._place_url(name)
            return Markup('<a class="place" href="../{}">{}</a>').format(url, name)

        periods = life_events(person, self.tree)
        told = {id(event.fact) for period in periods for event in period.facts}
        rest = [f for f in person.facts if id(f) not in told and _adds(f, person)]
        uncited = [
            fact
            for fact in person.facts
            if fact.tag in CITED_EVENTS and not fact.find(GedcomTag.SOUR)
        ]
        self._write(
            filters.page_url("persons", person_id),
            "person",
            person=person,
            lead=prose.lead(person, self.tree, person_link, place_link),
            birth=person.first(GedcomTag.BIRT),
            death=person.first(GedcomTag.DEAT),
            burial=person.first(GedcomTag.BURI),
            age=age_between(person.birth_date, person.death_date),
            warnings={
                "birth": [w for w in warnings if w.event == "birth"],
                "death": [w for w in warnings if w.event == "death"],
                "other": [w for w in warnings if not w.event],
            },
            periods=periods,
            notes=[f for f in rest if f.tag is GedcomTag.NOTE],
            facts=[f for f in rest if f.tag is not GedcomTag.NOTE],
            photos=[f"{ASSETS}/{name}" for name in photos],
            biography=self.biographer(person) if self.biographer else None,
            # Pointless to mention for every person if the file has no sources at all
            uncited=uncited if self.tree.sources else [],
        )

    def _write_surname(self, surname: Surname) -> None:
        persons = [(i, self.tree.persons[i]) for i in surname.persons]
        persons.sort(
            key=lambda item: (
                extract_year(item[1].birth_date) is None,
                sort_key(item[1].birth_date),
                item[1].display_name,
            )
        )
        self._write(
            f"surnames/{surname.slug}.html", "surname", surname=surname, persons=persons
        )

    def _write_place(self, place: Place) -> None:
        sections: dict[str, list] = {title: [] for title in PLACE_SECTIONS}
        sections[OTHER_EVENTS] = []
        titles = {tag: title for title, tags in PLACE_SECTIONS.items() for tag in tags}
        for event in sorted(
            place.events,
            key=lambda e: (extract_year(e.fact.date) is None, sort_key(e.fact.date)),
        ):
            sections[titles.get(event.fact.tag, OTHER_EVENTS)].append(event)
        self._write(
            f"places/{place.slug}.html",
            "place",
            place=place,
            sections={title: events for title, events in sections.items() if events},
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


def _surnames(tree: FamilyTree) -> dict[str, Surname]:
    """Group people by surname, ignoring case and using the most common spelling."""
    persons: dict[str, list[str]] = defaultdict(list)
    spellings: dict[str, Counter[str]] = defaultdict(Counter)
    for person_id, person in tree.persons.items():
        if person.surname:
            key = person.surname.casefold()
            persons[key].append(person_id)
            spellings[key][person.surname] += 1
    names = {key: found.most_common(1)[0][0] for key, found in spellings.items()}
    pages = slugs(names)
    return {key: Surname(names[key], pages[key], persons[key]) for key in names}


def _married(facts: list[Fact]) -> str:
    years = (extract_year(f.date) for f in facts if f.tag is GedcomTag.MARR)
    year = next(filter(None, years), None)
    return f"m. {year}" if year else ""


def _adds(fact: Fact, person: Person) -> bool:
    """Whether a fact says more than the top of the page already does."""
    if not fact.is_visible:
        return False
    if any(
        sub.is_visible and sub.tag not in (GedcomTag.PLAC, GedcomTag.DATE)
        for sub in fact.sub_facts
    ):
        return True
    match fact.tag:
        case GedcomTag.SEX | GedcomTag.BIRT | GedcomTag.DEAT | GedcomTag.BURI:
            return False
        case GedcomTag.NAME:
            return bool(fact.value) and fact.value != person.name
        case GedcomTag.TITL:
            return fact.value != person.title
    return True
