"""The family tree data model, built from parsed GEDCOM records."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from enum import Enum

from gedcom2wiki.gedcom.dates import extract_year
from gedcom2wiki.gedcom.tags import GedcomTag

UNKNOWN = "Unknown"
UNKNOWN_NAME = "Unknown name"
# Links and bookkeeping that mean nothing to a reader
HIDDEN_TAGS = (GedcomTag.OBJE, GedcomTag.RIN, GedcomTag.FAMC, GedcomTag.FAMS)
PHOTO_FORMS = ("jpg", "jpeg", "png", "gif")


class Sex(Enum):
    M = "Male"
    F = "Female"
    X = "Other"
    N = "Not recorded"
    U = "Unknown"

    @classmethod
    def parse(cls, code: str) -> Sex:
        return cls.__members__.get(code.strip().upper(), cls.U)


@dataclass(slots=True, eq=False)
class Fact:
    """One GEDCOM line, with the more deeply nested lines below it."""

    level: int
    tag: GedcomTag
    value: str = ""
    sub_facts: list[Fact] = field(default_factory=list)

    def find(self, tag: GedcomTag) -> Fact | None:
        """Return the first direct sub-fact with this tag."""
        return next((sub for sub in self.sub_facts if sub.tag is tag), None)

    def value_of(self, tag: GedcomTag) -> str | None:
        """Return the value of the first direct sub-fact with this tag, if not empty."""
        sub = self.find(tag)
        return sub.value or None if sub else None

    @property
    def date(self) -> str | None:
        return self.value_of(GedcomTag.DATE)

    @property
    def place(self) -> str | None:
        """The place, with even spacing: "Windsor,,England" is "Windsor, England"."""
        parts = (self.value_of(GedcomTag.PLAC) or "").split(",")
        return ", ".join(part.strip() for part in parts if part.strip()) or None

    @property
    def coordinates(self) -> tuple[float, float] | None:
        """The latitude and longitude, if the place has them: "N51.5" and "W0.1"."""
        place = self.find(GedcomTag.PLAC)
        position = place.find(GedcomTag.MAP) if place else None
        if position is None:
            return None
        latitude = _degrees(position.value_of(GedcomTag.LATI), "S", 90)
        longitude = _degrees(position.value_of(GedcomTag.LONG), "W", 180)
        if latitude is None or longitude is None:
            return None
        return latitude, longitude

    @property
    def label(self) -> str:
        """What to call the fact, using the TYPE that generic events carry."""
        if self.tag in (GedcomTag.EVEN, GedcomTag.FACT):
            return self.value_of(GedcomTag.TYPE) or self.tag.value
        return self.tag.value

    @property
    def is_visible(self) -> bool:
        """Whether this means something to a reader; "DIV N" says there was no divorce."""
        if self.tag is GedcomTag.DIV and self.value == "N":
            return False
        return self.tag not in HIDDEN_TAGS and not self.tag.name.startswith("_")


def _degrees(text: str | None, negative: str, limit: int) -> float | None:
    match = re.fullmatch(r"([NSEW]?)\s*(-?\d{1,3}(?:\.\d+)?)", (text or "").upper())
    if not match or abs(degrees := float(match[2])) > limit:
        return None
    return -degrees if match[1] == negative else degrees


def _photo_urls(media: Fact) -> list[str]:
    """Return the image files of an OBJE fact.

    FORM sits next to FILE in GEDCOM 5.5 and below it in 5.5.1.
    """
    shared_form = media.value_of(GedcomTag.FORM)
    files = [f for f in media.sub_facts if f.tag is GedcomTag.FILE and f.value]
    return [
        file.value
        for file in files
        if (file.value_of(GedcomTag.FORM) or shared_form or "").lower() in PHOTO_FORMS
    ]


@dataclass(slots=True, eq=False)
class Person:
    xref_id: str
    name: str | None = None
    surname: str | None = None
    sex: Sex | None = None
    birth_date: str | None = None
    death_date: str | None = None
    is_deceased: bool = False
    photo_urls: list[str] = field(default_factory=list)
    facts: list[Fact] = field(default_factory=list)
    famc: list[str] = field(default_factory=list)  # families they are a child in
    fams: list[str] = field(default_factory=list)  # families they are a spouse in

    def first(self, tag: GedcomTag) -> Fact | None:
        return next((fact for fact in self.facts if fact.tag is tag), None)

    @property
    def display_name(self) -> str:
        if self.name:
            return self.name
        return f"{UNKNOWN_NAME} ({self.title})" if self.title else UNKNOWN_NAME

    @property
    def title(self) -> str | None:
        """The first title, such as "Queen of England"."""
        titles = (f.value for f in self.facts if f.tag is GedcomTag.TITL and f.value)
        return next(titles, None)

    @property
    def sort_key(self) -> tuple[str, str]:
        """Order by surname, or by the last word of a name without one."""
        if not self.name:
            return "", self.xref_id
        name = self.name.casefold()
        return (self.surname or name.split()[-1]).casefold(), name

    @property
    def death(self) -> str:
        """The death date, or whether the person is recorded as dead at all."""
        return self.death_date or ("Dead" if self.is_deceased else "Alive")

    @classmethod
    def from_record(cls, record: Fact) -> Person:
        person = cls(record.value)
        for fact in record.sub_facts:
            person._add_fact(fact)
        return person

    def _add_fact(self, fact: Fact) -> None:
        match fact.tag:
            case GedcomTag.SEX:
                self.sex = Sex.parse(fact.value)
            case GedcomTag.BIRT:
                self.birth_date = self.birth_date or fact.date
            case GedcomTag.DEAT:
                self.death_date = self.death_date or fact.date
                self.is_deceased |= fact.value == "Y" or fact.date is not None
            case GedcomTag.NAME:
                # Slashes mark the surname: "Victoria /Hanover/". Some programs use
                # underscores to keep words together: "Edward_VII /Wettin/"
                value = fact.value.replace("_", " ")
                _, _, rest = value.partition("/")
                surname = " ".join(rest.partition("/")[0].split())
                name = " ".join(value.replace("/", " ").split())
                fact = replace(fact, value=name)
                if self.name is None and name:  # the first name is the preferred one
                    self.name, self.surname = name, surname or None
            case GedcomTag.OBJE:
                self.photo_urls += _photo_urls(fact)
        self.facts.append(fact)


@dataclass(slots=True, eq=False)
class Family:
    xref_id: str
    husb: str | None = None
    wife: str | None = None
    children: list[str] = field(default_factory=list)
    facts: list[Fact] = field(default_factory=list)
    name: str = UNKNOWN

    def first(self, tag: GedcomTag) -> Fact | None:
        return next((fact for fact in self.facts if fact.tag is tag), None)

    @property
    def parents(self) -> list[str]:
        return [p for p in (self.husb, self.wife) if p]

    @property
    def marriage_year(self) -> int | None:
        years = (extract_year(f.date) for f in self.facts if f.tag is GedcomTag.MARR)
        return next((year for year in years if year is not None), None)

    @classmethod
    def from_record(cls, record: Fact) -> Family:
        family = cls(record.value)
        for fact in record.sub_facts:
            match fact.tag:
                case GedcomTag.HUSB:
                    family.husb = fact.value
                case GedcomTag.WIFE:
                    family.wife = fact.value
                case GedcomTag.CHIL:
                    family.children.append(fact.value)
                case _:
                    family.facts.append(fact)
                    continue
            if fact.sub_facts:  # keep links that carry details of their own
                family.facts.append(fact)
        return family


@dataclass(slots=True, eq=False)
class Source:
    xref_id: str
    title: str | None = None
    origin: str | None = None
    publisher: str | None = None
    link: str | None = None
    facts: list[Fact] = field(default_factory=list)

    @property
    def display_name(self) -> str:
        return self.title or self.xref_id

    @classmethod
    def from_record(cls, record: Fact) -> Source:
        source = cls(record.value)
        for fact in record.sub_facts:
            match fact.tag:
                case GedcomTag.TITL:
                    source.title = fact.value
                case GedcomTag._TYPE:
                    source.origin = fact.value
                case GedcomTag.PUBL:
                    source.publisher = fact.value
                case GedcomTag.FILE:
                    source.link = fact.value
                case _:
                    source.facts.append(fact)
                    continue
            if fact.sub_facts:
                source.facts.append(fact)
        return source


@dataclass(slots=True, eq=False)
class FamilyTree:
    persons: dict[str, Person] = field(default_factory=dict)
    families: dict[str, Family] = field(default_factory=dict)
    sources: dict[str, Source] = field(default_factory=dict)
    header: Fact | None = None
    trailer: Fact | None = None
    other_records: list[Fact] = field(default_factory=list)

    @classmethod
    def from_records(cls, records: Iterable[Fact]) -> FamilyTree:
        tree = cls()
        for record in records:
            match record.tag:
                case GedcomTag.HEAD:
                    tree.header = record
                case GedcomTag.TRLR:
                    tree.trailer = record
                case GedcomTag.INDI:
                    tree.persons[record.value] = Person.from_record(record)
                case GedcomTag.FAM:
                    tree.families[record.value] = Family.from_record(record)
                case GedcomTag.SOUR:
                    tree.sources[record.value] = Source.from_record(record)
                case _:
                    tree.other_records.append(record)
        tree._link_families()
        return tree

    def known(self, ids: Iterable[str], besides: str | None = None) -> list[str]:
        """Return the IDs of people who are in the file, leaving out one of them."""
        return [i for i in ids if i in self.persons and i != besides]

    def _link_families(self) -> None:
        """Name each family after its parents and link its members back to it."""
        for fam_id, family in self.families.items():
            parents = [self.persons[p] for p in family.parents if p in self.persons]
            for parent in parents:
                parent.fams.append(fam_id)
            names = [p.name for p in parents if p.name]
            family.name = " and ".join(names) or UNKNOWN
            for child_id in family.children:
                if child_id in self.persons:
                    self.persons[child_id].famc.append(fam_id)
