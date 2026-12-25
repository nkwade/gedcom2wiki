"""Collect the places in a tree and find where they are on a map.

Places are looked up in a list that comes with the program, never online: where a family
lived is private.
"""

import gzip
import logging
import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from gedcom2wiki.gedcom.model import Fact, FamilyTree

log = logging.getLogger(__name__)

GAZETTEER = Path(__file__).parent / "data" / "gazetteer.tsv.gz"

COUNTRY, REGION, DISTRICT, TOWN = "C", "R", "D", "T"
# How much likelier a town is than the region of the same name around it, as a power
# of ten of its population. "Berlin" is the city, but "Normandy" is not a village.
TOWN_BONUS = 0.5
# How much it counts that the tree often names a country, compared to population
COUNTRY_WEIGHT = 1.5
# Other spellings include odd ones, such as "Whitehall" for Atlanta
OTHER_SPELLING_PENALTY = 2
CITY = 50_000  # large enough for an old name, such as "Leghorn", to be known
NEARBY_KM = 25  # how close "Iver" must be to "Windsor" in "Iver, Windsor"
KM_PER_DEGREE = 111
RARE_COUNTRY = 0.02  # share of the places that name one

# Old and short names, and the name to look for instead
ALIASES = {
    # Countries
    **dict.fromkeys(("great britain", "uk", "britain", "g b"), "united kingdom"),
    **dict.fromkeys(("u s a", "us", "u s", "united states of america"), "usa"),
    **dict.fromkeys(("west germany", "east germany", "german empire"), "germany"),
    **dict.fromkeys(("holland", "netherlands"), "the netherlands"),
    **dict.fromkeys(("czechoslovakia", "czech republic", "bohemia"), "czechia"),
    **dict.fromkeys(("ussr", "u s s r", "soviet union", "russian empire"), "russia"),
    **dict.fromkeys(("ottoman empire", "turkey"), "turkiye"),
    "moravia": "brno",
    "austria hungary": "austria",
    "yugoslavia": "serbia",
    "palestine": "palestinian territory",
    "persia": "iran",
    "siam": "thailand",
    "ceylon": "sri lanka",
    "burma": "myanmar",
    "rhodesia": "zimbabwe",
    "livonia": "latvia",
    # Regions, mostly by their old capital
    "alsace": "strasbourg",
    "lorraine": "nancy",
    "anjou": "angers",
    "aquitaine": "bordeaux",
    "burgundy": "dijon",
    "savoy": "chambery",
    "castile": "valladolid",
    "pomerania": "szczecin",
    "silesia": "wroclaw",
    "konigsberg": "kaliningrad",
    # English counties
    "beds": "bedfordshire",
    "berks": "berkshire",
    "bucks": "buckinghamshire",
    "cambs": "cambridgeshire",
    "glos": "gloucestershire",
    "hants": "hampshire",
    "herts": "hertfordshire",
    "lancs": "lancashire",
    "leics": "leicestershire",
    "lincs": "lincolnshire",
    "middlesex": "london",
    "northants": "northamptonshire",
    "notts": "nottinghamshire",
    "oxon": "oxford",
    "salop": "shropshire",
    "staffs": "staffordshire",
    "wilts": "wiltshire",
    "worcs": "worcestershire",
    "yorks": "york",
    "yorkshire": "york",
    # The best-known building not named after its town
    **dict.fromkeys(("buckingham palace", "buckingham house"), "london"),
}
# Buildings are often named after their town: "Windsor Castle"
BUILDING = re.compile(
    r"\b(?:abbey|castle|cathedral|chapel|chap|church|convent|monastery|palace|priory"
    r"|schloss|tower of)\b"
)
NEAR = re.compile(r"^(?:near|nr|by|at|of|in)\b\s*")


def simplify(name: str) -> str:
    """Drop accents, case and punctuation, so spellings can be compared."""
    plain = unicodedata.normalize("NFKD", name.replace("ß", "ss")).casefold()
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    words = re.sub(r"[^\w\s]|_", " ", plain.replace("'", "")).split()
    return " ".join("saint" if word in ("st", "saint") else word for word in words)


@dataclass(frozen=True, slots=True)
class Location:
    lat: float
    lon: float
    name: str = ""  # what was found, or empty if the file gave the position
    approximate: bool = False  # only a region, or a building's likely town


@dataclass(frozen=True, slots=True)
class PlaceEvent:
    fact: Fact
    persons: tuple[str, ...]
    family: str | None = None


@dataclass(slots=True, eq=False)
class Place:
    name: str
    slug: str = ""  # the name of its page
    events: list[PlaceEvent] = field(default_factory=list)
    location: Location | None = None


@dataclass(frozen=True, slots=True)
class Entry:
    """A line of the gazetteer."""

    kind: str
    name: str
    lat: float
    lon: float
    country: str
    region: str
    population: int
    other_spelling: bool  # whether it was found by a name that is not its main one

    def is_near(self, other: "Entry") -> bool:
        north = (self.lat - other.lat) * KM_PER_DEGREE
        east = (self.lon - other.lon) * KM_PER_DEGREE * math.cos(math.radians(self.lat))
        return math.hypot(north, east) <= NEARBY_KM

    def contains(self, other: "Entry") -> bool:
        if self.kind == TOWN:
            return False
        return self.country == other.country and (
            self.kind == COUNTRY or self.region == other.region
        )


def slugs(names: dict[str, str]) -> dict[str, str]:
    """Return a page name for each key, all different even where case is ignored."""
    taken: set[str] = set()
    found = {}
    for key, name in sorted(names.items()):
        words = re.findall(r"[a-z0-9]+", simplify(name))
        base = "-".join(words)[:80].strip("-") or "other"
        slug, number = base, 2
        while slug in taken:
            slug, number = f"{base}-{number}", number + 1
        taken.add(slug)
        found[key] = slug
    return found


def place_key(name: str) -> str:
    """Return what makes two spellings the same place."""
    return " ".join(name.casefold().split())


def collect_places(tree: FamilyTree) -> dict[str, Place]:
    """Return every place that something happened at, by its key, with a location."""
    places: dict[str, Place] = {}

    def add(facts: Iterable[Fact], persons: tuple[str, ...], family: str | None):
        for fact in facts:
            if fact.place and fact.is_visible:
                place = places.setdefault(place_key(fact.place), Place(fact.place))
                place.events.append(PlaceEvent(fact, persons, family))
                place.location = place.location or _given_location(fact)

    for person_id, person in tree.persons.items():
        add(person.facts, (person_id,), None)
    for family_id, family in tree.families.items():
        spouses = tuple(i for i in family.parents if i in tree.persons)
        add(family.facts, spouses, family_id)

    names = {key: place.name for key, place in places.items()}
    for key, slug in slugs(names).items():
        places[key].slug = slug

    unknown = [place for place in places.values() if not place.location]
    if unknown:
        finder = Finder([place.name for place in unknown])
        for place in unknown:
            place.location = finder.find(place.name)
    found = sum(place.location is not None for place in places.values())
    log.info("Found %d of %d places for the map", found, len(places))
    return places


def _given_location(fact: Fact) -> Location | None:
    if not (coordinates := fact.coordinates):
        return None
    return Location(*coordinates)


class Finder:
    """Looks up places in the gazetteer."""

    def __init__(self, names: list[str]) -> None:
        # Reading only the entries that can be needed is much faster than all of them
        wanted = {
            spelling
            for name in names
            for part in _parts(name)
            for spelling in (part, _without_building(part))
        }
        self.entries: dict[str, list[Entry]] = defaultdict(list)
        self.areas: dict[tuple[str, str], str] = {}
        with gzip.open(GAZETTEER, "rt", encoding="utf-8") as file:
            for line in file:
                self._read(line.rstrip("\n").split("\t"), wanted)
        # How often the tree names each country, to choose between towns' namesakes
        self.countries = Counter(
            country for name in names for country in self._countries(name)
        )

    def _read(self, columns: list[str], wanted: set[str]) -> None:
        kind, name, others, lat, lon, country, region, population = columns
        if kind in (COUNTRY, REGION):
            self.areas[country, region] = name
        main = simplify(name)
        for spelling in {main, *others.split("|")} & wanted:
            entry = Entry(
                *(kind, name, float(lat), float(lon), country, region),
                *(int(population), spelling != main),
            )
            self.entries[spelling].append(entry)

    def _countries(self, name: str) -> set[str]:
        entries = [e for part in _parts(name)[-1:] for e in self.entries[part]]
        countries = {e.country for e in entries if e.kind == COUNTRY}
        return countries or {e.country for e in entries if e.kind == REGION}

    def find(self, name: str) -> Location | None:
        """Return where a place is, trying its parts from most to least exact."""
        parts = _parts(name)
        best_area: Entry | None = None
        for look_for, approximate in ((_same, False), (_without_building, True)):
            for i, part in enumerate(parts):
                spelling = look_for(part)
                if approximate and spelling == part:
                    continue
                entry = self._best(spelling, parts[i + 1 :])
                if entry and entry.kind == TOWN:
                    # A lone name in a country the tree hardly mentions is a wild guess
                    share = self.countries[entry.country] / (
                        self.countries.total() or 1
                    )
                    unsure = len(parts) == 1 and share < RARE_COUNTRY
                    if unsure and entry.other_spelling and entry.population < CITY:
                        continue
                    return self._location(entry, approximate or unsure)
                best_area = best_area or entry
        return self._location(best_area, True) if best_area else None

    def _best(self, spelling: str, around: list[str]) -> Entry | None:
        """Return the likeliest entry, given the larger areas named after it."""
        areas = [[e for e in self.entries[a] if e.kind != TOWN] for a in around]
        areas = [named for named in areas if named]
        # A part that only names a town, such as "near Paris", must be close to it
        next_town = self._best(around[0], around[1:]) if around else None
        if next_town and (
            next_town.kind != TOWN
            or next_town.other_spelling
            or around[0] in ALIASES.values()  # a region, looked up by its capital
        ):
            next_town = None
        next_areas = (
            [e for e in self.entries[around[0]] if e.kind != TOWN] if around else []
        )

        def fit(entry: Entry) -> int:
            if (
                next_town
                and entry.kind == TOWN
                and not entry.is_near(next_town)
                and not any(area.contains(entry) for area in next_areas)
            ):
                return 0
            return sum(any(a.contains(entry) for a in named) for named in areas) + 1

        def likelihood(entry: Entry) -> float:
            return (
                math.log10(1 + entry.population)
                + math.log10(1 + self.countries[entry.country]) * COUNTRY_WEIGHT
                + (TOWN_BONUS if entry.kind == TOWN else 0)
                - (OTHER_SPELLING_PENALTY if entry.other_spelling else 0)
            )

        fitting = [e for e in self.entries[spelling] if fit(e) > bool(areas)]
        return max(fitting, key=lambda e: (fit(e), likelihood(e)), default=None)

    def _location(self, entry: Entry, approximate: bool) -> Location:
        names = [entry.name]
        if entry.kind != COUNTRY:
            keys = ((entry.country, entry.region), (entry.country, ""))
            names += [self.areas[k] for k in keys if k in self.areas]
        unique = dict.fromkeys(names)
        return Location(entry.lat, entry.lon, ", ".join(unique), approximate)


def _same(part: str) -> str:
    return part


def _without_building(part: str) -> str:
    rest = " ".join(BUILDING.sub(" ", part).split())
    return ALIASES.get(rest, rest)


def _parts(name: str) -> list[str]:
    """Split "Windsor, Castle, Berks" into "windsor castle" and "berkshire"."""
    parts: list[str] = []
    for part in name.split(","):
        part = NEAR.sub("", simplify(part))
        if _without_building(part):
            parts.append(part)
        elif parts and part:  # only says "Castle"
            parts[-1] += f" {part}"
    return [ALIASES.get(part, part) for part in parts]
