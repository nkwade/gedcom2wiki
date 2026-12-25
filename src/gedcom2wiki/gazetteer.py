"""Find where a place is from its name, with a list that comes with the program.

A name such as "Cedar Creek, Delaware Co., Pa., USA" is read from its largest area to its
smallest. Every part has to be inside, or next to, the ones after it. So if there is no
Cedar Creek there, the answer is Delaware County and not a Cedar Creek in another state.
"""

import gzip
import math
import re
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path

GAZETTEER = Path(__file__).parent / "data" / "gazetteer.tsv.gz"

COUNTRY, REGION, DISTRICT, TOWN = "C", "R", "D", "T"
OLD_REGION = "O"  # an area that no longer exists, known by a town in it

KM_PER_DEGREE = 111
NEAR_TOWN_KM = 30  # "Iver, Windsor"
NEAR_DISTRICT_KM = 75  # from its middle: borders of counties have changed
NEAR_OLD_REGION_KM = 200
# The borders of states here did not change much. Elsewhere a town may no longer be in
# the region it once was in: "Minden, Saxony"
FIXED_REGIONS = {"US", "CA", "AU"}
NORTHERN_IRELAND = ("GB", "NIR")

# How likely an entry is meant, as powers of ten of its population
KIND_BONUS = {TOWN: 0.5, DISTRICT: -1}
OTHER_SPELLING_PENALTY = 1.5  # there are odd ones, such as "Whitehall" for Atlanta
COUNTRY_WEIGHT = 1.5  # for how often the tree names the country

CITY = 50_000  # large enough to be meant by its name alone
RARE_COUNTRY = 0.02  # share of the places that name one
RIVAL = 1.5  # how much less likely a namesake can be and still cause doubt

# Other names for the same area or town
ALIASES = {
    # Countries
    **dict.fromkeys(("great britain", "uk", "britain", "g b"), "united kingdom"),
    **dict.fromkeys(("u s a", "us", "u s", "united states of america"), "usa"),
    **dict.fromkeys(("west germany", "east germany", "german empire"), "germany"),
    **dict.fromkeys(("holland", "netherlands"), "the netherlands"),
    **dict.fromkeys(("czechoslovakia", "czech republic", "bohemia"), "czechia"),
    **dict.fromkeys(("ussr", "u s s r", "soviet union", "russian empire"), "russia"),
    **dict.fromkeys(("ottoman empire", "turkey"), "turkiye"),
    **dict.fromkeys(("ire", "eire", "irish free state"), "ireland"),
    "austria hungary": "austria",
    "yugoslavia": "serbia",
    "palestine": "palestinian territory",
    "persia": "iran",
    "siam": "thailand",
    "ceylon": "sri lanka",
    "burma": "myanmar",
    "rhodesia": "zimbabwe",
    "livonia": "latvia",
    # American states, besides the two letters used by the post
    **dict.fromkeys(("cal", "calif"), "california"),
    **dict.fromkeys(("penn", "penna"), "pennsylvania"),
    **dict.fromkeys(("neb", "nebr"), "nebraska"),
    **dict.fromkeys(("ore", "oreg"), "oregon"),
    **dict.fromkeys(("wis", "wisc"), "wisconsin"),
    "ala": "alabama",
    "ariz": "arizona",
    "ark": "arkansas",
    "colo": "colorado",
    "conn": "connecticut",
    "d c": "district of columbia",
    "fla": "florida",
    "ill": "illinois",
    "ind": "indiana",
    "kans": "kansas",
    "mass": "massachusetts",
    "mich": "michigan",
    "minn": "minnesota",
    "miss": "mississippi",
    "mont": "montana",
    "n c": "north carolina",
    "n d": "north dakota",
    "n h": "new hampshire",
    "n j": "new jersey",
    "n m": "new mexico",
    "n y": "new york",
    "nev": "nevada",
    "okla": "oklahoma",
    "r i": "rhode island",
    "s c": "south carolina",
    "s d": "south dakota",
    "tenn": "tennessee",
    "tex": "texas",
    "w va": "west virginia",
    "wash": "washington",
    "wyo": "wyoming",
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
    "northants": "northamptonshire",
    "notts": "nottinghamshire",
    "oxon": "oxfordshire",
    "salop": "shropshire",
    "staffs": "staffordshire",
    "wilts": "wiltshire",
    "worcs": "worcestershire",
    "yorks": "yorkshire",
    # The best-known buildings not named after their town
    **dict.fromkeys(("buckingham palace", "buckingham house"), "london"),
    **dict.fromkeys(("whitehall palace", "whitehall"), "london"),
}
# Areas that no longer exist, and a town in them
OLD_REGIONS = {
    "alsace": "strasbourg",
    "anjou": "angers",
    "aquitaine": "bordeaux",
    "burgundy": "dijon",
    "castile": "valladolid",
    "konigsberg": "kaliningrad",
    "lorraine": "nancy",
    "moravia": "brno",
    "pomerania": "szczecin",
    "savoy": "chambery",
    "silesia": "wroclaw",
    # Counties
    "down": "downpatrick",
    "dunbartonshire": "dumbarton",
    "fermanagh": "enniskillen",
    "middlesex": "london",
    "tyrone": "omagh",
}

# Buildings are often named after their town: "Windsor Castle"
BUILDING = re.compile(
    r"\b(?:abbey|castle|cathedral|chapel|chap|church|convent|monastery|palace|priory"
    r"|schloss|tower of)\b"
)
# What can be inside a town, unlike a village next to it
INSIDE_TOWN = re.compile(
    rf"\d|{BUILDING.pattern}|\b(?:academy|avenue|ave|cemetery|court|hall|hospital"
    r"|hotel|hospitals|house|mausoleum|park|road|rd|school|square|sq|street|university)\b"
)
NEAR = re.compile(r"^(?:near|nr|by|at|of|in)\b\s*")
COUNTY = re.compile(r"^(?:county of|county|co|cty)\b\s*|\s*\b(?:county|co|cty)$")
SETTLEMENT = re.compile(
    r"^(?:city|town|village|borough) of\b\s*|\s*\b(?:city|town|village|borough|boro)$"
)
# A township can be far from the town of the same name
PART_OF_AREA = re.compile(r"^township of\b\s*|\s*\b(?:township|twp|ward|district)$")
# Some programs put commas where a name wrapped: "St. Germain-en-, Laye"
LINE_BREAK = re.compile(r"-\s*,\s*|\s*,\s*-")
CONTINENTS = {"africa", "america", "asia", "europe", "north america", "south america"}
LAST_NUMBERS = re.compile(r"(?:\s*\b\d+)+$")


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
    approximate: bool = False  # only the area is known, or the town is a guess


@dataclass(frozen=True, slots=True)
class Entry:
    """A line of the gazetteer."""

    kind: str
    name: str
    lat: float
    lon: float
    country: str
    region: str
    district: str
    population: int
    other_spelling: bool = False  # a town found by a name that is not its main one

    def distance(self, other: "Entry") -> float:
        """Return the distance in kilometers, precise enough for nearby places."""
        north = self.lat - other.lat
        east = (self.lon - other.lon) * math.cos(math.radians(self.lat))
        return math.hypot(north, east) * KM_PER_DEGREE

    def is_in(self, area: "Entry") -> bool:
        """Tell whether this is a smaller place in an area, or next to a town."""
        if area.kind == COUNTRY:
            here = (self.country, self.region)
            return self.kind != COUNTRY and (
                self.country == area.country
                or (area.country == "IE" and here == NORTHERN_IRELAND)
            )
        if area.kind == REGION:
            return self.kind in (DISTRICT, TOWN, OLD_REGION) and (
                (self.country, self.region) == (area.country, area.region)
            )
        if self.kind != TOWN or self.country != area.country:
            return False
        if area.kind == TOWN:
            return 0 < self.distance(area) <= NEAR_TOWN_KM
        if area.kind == OLD_REGION:
            return self.distance(area) <= NEAR_OLD_REGION_KM
        same = (self.region, self.district) == (area.region, area.district)
        return same or self.distance(area) <= NEAR_DISTRICT_KM


@dataclass(frozen=True, slots=True)
class Match:
    entries: list[Entry]  # likeliest first
    guess: bool = False


class Finder:
    """Looks up places in the gazetteer."""

    def __init__(self, names: list[str]) -> None:
        # Keeping only the towns that can be needed is much faster than all of them
        wanted = {
            spelling
            for name in names
            for part in LINE_BREAK.sub("-", name).split(",")
            for phrase in _phrases(simplify(part))
            for spelling, *_ in _readings(phrase)
        }
        self.entries: dict[str, list[Entry]] = defaultdict(list)
        self.areas: dict[tuple[str, str], str] = {}
        for main, columns in _rows():
            self._read(main, columns, wanted)
        self.area_names = {
            spelling
            for spelling, entries in self.entries.items()
            if any(entry.kind in (COUNTRY, REGION) for entry in entries)
        }
        # How often the tree names each country, to choose between towns' namesakes
        self.countries = Counter(
            country for name in names for country in self._countries(name)
        )

    def _read(self, main: str, columns: list[str], wanted: set[str]) -> None:
        kind, name, others, lat, lon, country, region, district, population = columns
        codes = country, region, district
        spellings = {main, *others.split("|")} - {""}
        if kind in (COUNTRY, REGION):
            self.areas[codes[0], codes[1]] = name
        else:
            spellings &= wanted
        for spelling in spellings:
            self.entries[spelling].append(
                Entry(
                    *(kind, name, float(lat), float(lon)),
                    *codes,
                    population=int(population),
                    other_spelling=kind == TOWN and spelling != main,
                )
            )

    def _countries(self, name: str) -> set[str]:
        if not (parts := self._split(name)):
            return set()
        entries = self.entries[ALIASES.get(parts[-1], parts[-1])]
        for kind in (COUNTRY, REGION):
            if countries := {e.country for e in entries if e.kind == kind}:
                return countries
        return set()

    def _split(self, name: str) -> list[str]:
        """Split a name into simplified parts, from the smallest to the largest."""
        name = LINE_BREAK.sub("-", name)
        texts = [text.strip() for text in name.split(",")]
        parts: list[str] = []
        for i, text in enumerate(texts):
            is_last = not any(self._is_area(later) for later in texts[i + 1 :])
            for piece in self._split_off_area(text) if is_last else [text]:
                part = LAST_NUMBERS.sub("", NEAR.sub("", simplify(piece)))
                if part in CONTINENTS:
                    continue
                if BUILDING.sub("", part).strip():
                    parts.append(part)
                elif parts and part:  # "Windsor, Castle"
                    parts[-1] += f" {part}"
        # "Lancaster, PA, Trinity Church": the church is the smallest
        areas = [i for i, part in enumerate(parts) if self._is_area(part)]
        end = areas[-1] + 1 if areas else len(parts)
        return parts[end:] + parts[:end]

    def _is_area(self, text: str) -> bool:
        part = simplify(text)
        return ALIASES.get(part, part) in self.area_names

    def _split_off_area(self, text: str) -> list[str]:
        """Split "Erie PA 16501" and "PA Nursing Home", which lack a comma."""
        if self._is_area(text):
            return [text]
        words = re.sub(r"[\s\d-]+$", "", text).split()

        def is_area(*some: str) -> bool:
            # In lowercase, "in" and "de" are words and not Indiana and Delaware
            joined = " ".join(some)
            short = len(re.sub(r"\W", "", joined)) <= 2
            return self._is_area(joined) and (joined.isupper() or not short)

        for count in (3, 2, 1):
            start, end = words[:-count], words[-count:]
            if start and is_area(*end) and start[-1].casefold() != "new":
                return [" ".join(start), " ".join(end)]
        if len(words) > 1 and len(words[0]) == 2 and is_area(words[0]):
            return [words[0], " ".join(words[1:])]
        return [text]

    def find(self, name: str) -> Location | None:
        """Return where a place is, as exactly as its name allows."""
        waiting = self._split(name)
        is_alone = len(waiting) == 1
        area: Match | None = None
        unknown: list[str] = []  # smaller than the area, but not in the gazetteer
        while waiting:
            part = waiting.pop()
            match = self._match(part, area)
            if not match and area and not unknown and area.entries[0].kind != TOWN:
                match, rest = self._match_end(part, area)
                # Only an area can have something smaller before it: "Bucks Bristol
                # Twp" is the town of Bristol in Bucks County
                if match and match.entries[0].kind != TOWN:
                    waiting.append(rest)
            if match:
                area, unknown = match, []
            else:
                unknown.append(part)
        if not area:
            return None
        return self._location(area, unknown, is_alone)

    def _match(self, part: str, area: Match | None) -> Match | None:
        """Return the entries a part can mean inside the area found so far."""
        for spelling, kinds, guess in _readings(part):
            entries = [e for e in self.entries[spelling] if e.kind in kinds]
            if kinds == OLD_REGION:
                towns = (e for e in self.entries[spelling] if e.kind == TOWN)
                entries = [
                    replace(e, kind=OLD_REGION) for e in towns if not e.other_spelling
                ]
            found = entries
            if area:
                found = [e for e in entries if any(e.is_in(a) for a in area.entries)]
                if not found:
                    found = self._moved(entries, area)
                    guess = guess or (bool(found) and found[0].kind != COUNTRY)
            if area and guess:  # "Tower of London, London" is no other London
                found = [e for e in found if e not in area.entries]
            if found:
                found.sort(key=self._likelihood, reverse=True)
                if not area and found[0].kind == TOWN:
                    found = [e for e in found if e.country == found[0].country]
                return Match(found, guess)
        return None

    def _match_end(self, part: str, area: Match) -> tuple[Match | None, str]:
        """Match the last words of "Oak Hill Cemetery West Chester"."""
        words = part.split()
        for start in range(1, len(words)):
            end = " ".join(words[start:])
            if INSIDE_TOWN.fullmatch(end):
                continue
            if match := self._match(end, area):
                # In a whole country, there are too many towns to be sure
                guess = match.guess or area.entries[0].kind == COUNTRY
                return Match(match.entries, guess), " ".join(words[:start])
        return None, ""

    @staticmethod
    def _moved(entries: list[Entry], area: Match) -> list[Entry]:
        """Return entries that were in the area when its borders were different."""
        largest = area.entries[0]
        if largest.kind == COUNTRY:  # "Ireland, United Kingdom"
            return [e for e in entries if e.kind == COUNTRY and e != largest]
        if largest.kind == REGION and largest.country not in FIXED_REGIONS:
            return [
                e
                for e in entries
                if e.kind == TOWN
                and e.country == largest.country
                and not e.other_spelling
            ]
        return []

    def _likelihood(self, entry: Entry) -> float:
        return (
            math.log10(1 + entry.population)
            + math.log10(1 + self.countries[entry.country]) * COUNTRY_WEIGHT
            + KIND_BONUS.get(entry.kind, 0)
            - (OTHER_SPELLING_PENALTY if entry.other_spelling else 0)
        )

    def _has_rival(self, best: Entry, others: list[Entry]) -> bool:
        """Tell whether another town of that name could be meant just as well."""
        return any(
            other.kind == TOWN
            and other.distance(best) > NEAR_DISTRICT_KM
            and self._likelihood(other) > self._likelihood(best) - RIVAL
            for other in others
        )

    def _location(
        self, match: Match, unknown: list[str], is_alone: bool
    ) -> Location | None:
        best, *others = match.entries
        approximate = (
            match.guess
            or best.kind != TOWN
            or self._has_rival(best, others)
            # "Nowhere, Galway": a village in the county, not in the city
            or (
                any(not INSIDE_TOWN.search(part) for part in unknown)
                and any(other.kind == DISTRICT for other in others)
            )
        )
        if is_alone and not approximate:
            share = self.countries[best.country] / (self.countries.total() or 1)
            approximate = share < RARE_COUNTRY or self._has_rival(
                best, self.entries[simplify(best.name)]
            )
            # "Xyzzy" or "born 1910?" are not towns far from the rest of the family
            is_known = not best.other_spelling and self.countries[best.country]
            if approximate and not is_known and best.population < CITY:
                return None
        names = [best.name]
        if best.kind != COUNTRY:
            keys = ((best.country, best.region), (best.country, ""))
            names += [self.areas[key] for key in keys if key in self.areas]
        return Location(
            best.lat, best.lon, ", ".join(dict.fromkeys(names)), approximate
        )


def _rows() -> Iterator[tuple[str, list[str]]]:
    """Read the simplified name and the columns of each line of the gazetteer."""
    with gzip.open(GAZETTEER, "rt", encoding="utf-8") as file:
        for line in file:
            columns = line.rstrip("\n").split("\t")
            yield simplify(columns[1]), columns


def _phrases(text: str) -> set[str]:
    """Return every run of words in a text."""
    words = text.split()
    count = len(words)
    return {" ".join(words[i:j]) for i in range(count) for j in range(i + 1, count + 1)}


def _readings(part: str) -> list[tuple[str, str, bool]]:
    """Return what a part can stand for, best first.

    Each has a spelling to look up, the kinds of entries it can be, and whether it is only
    a guess.
    """
    anything = COUNTRY + REGION + DISTRICT + TOWN
    readings = [(part, anything, False)]
    if county := COUNTY.sub("", part):
        if county != part:
            readings = [(county, REGION + DISTRICT, False), (county, OLD_REGION, False)]
        if county in OLD_REGIONS:
            readings.insert(0, (OLD_REGIONS[county], OLD_REGION, False))
        elif county.endswith("shire"):  # "Ayrshire"
            readings.append((county.removesuffix("shire"), OLD_REGION, False))
    for pattern, guess in ((SETTLEMENT, False), (PART_OF_AREA, True), (BUILDING, True)):
        rest = " ".join(pattern.sub(" ", part).split())
        if rest and rest != part:
            readings.append((rest, TOWN, guess))
    return [(ALIASES.get(text, text), kinds, guess) for text, kinds, guess in readings]
