"""Rebuild src/gedcom2wiki/data/gazetteer.tsv.gz from the GeoNames downloads.

Download cities1000.zip, admin1CodesASCII.txt, admin2Codes.txt and countryInfo.txt from
https://download.geonames.org/export/dump/ into one folder, then run:

    uv run python tools/build_gazetteer.py FOLDER

Each line has: kind, display name, other spellings, latitude, longitude, country code,
region code, district code and population. The kind is C for a country, R for a region (such as a state),
D for a district (such as a county) and T for a town.
"""

import csv
import gzip
import io
import re
import sys
import zipfile
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path

from gedcom2wiki.gazetteer import GAZETTEER, simplify

SPELLINGS_FROM = 5_000  # population from which a town's other spellings are kept


def rows(text: io.TextIOBase | list[str]) -> Iterator[list[str]]:
    lines = (line for line in text if not line.startswith("#"))
    return csv.reader(lines, delimiter="\t", quoting=csv.QUOTE_NONE)


def table(path: Path) -> Iterator[list[str]]:
    return rows(path.read_text(encoding="utf-8").splitlines())


def spellings(name: str, others: list[str]) -> str:
    """Return the other spellings in Latin letters, simplified like a search is."""
    found = {simplify(other) for other in others if len(other) > 3}
    latin = {s for s in found if s.isascii() and any(c.isalpha() for c in s)}
    return "|".join(sorted(latin - {simplify(name), ""}))


def middle(towns: list[tuple[float, float, int]], axis: int) -> float:
    """Return the median by population, which far islands do not pull into the sea."""
    left = sum(town[2] for town in towns) / 2
    for town in sorted(towns, key=lambda town: town[axis]):
        left -= town[2]
        if left <= 0:
            return town[axis]
    raise ValueError("no towns")


def main(folder: Path) -> None:
    towns = []
    # Regions have no position of their own in these files: use where their people live
    members: dict[tuple[str, ...], list[tuple[float, float, int]]] = defaultdict(list)
    with (
        zipfile.ZipFile(folder / "cities1000.zip") as archive,
        archive.open("cities1000.txt") as file,
    ):
        for row in rows(io.TextIOWrapper(file, encoding="utf-8")):
            _, name, ascii_name, others, lat, lon, _, _, country, *_ = row
            region, district, population = row[10], row[11], int(row[14] or 0)
            spelled = others.split(",") if population >= SPELLINGS_FROM else []
            towns.append(
                (
                    *("T", name, spellings(name, [ascii_name, *spelled])),
                    *(f"{float(lat):.3f}", f"{float(lon):.3f}"),
                    *(country, region, district, population),
                )
            )
            weight = max(population, 500)
            for key in ((country,), (country, region), (country, region, district)):
                members[key].append((float(lat), float(lon), weight))

    def area(kind: str, name: str, others: list[str], *key: str) -> tuple | None:
        if key not in members:
            return None
        weight = sum(town[2] for town in members[key])
        region, district = (*key[1:], "", "")[:2]
        position = (f"{middle(members[key], axis):.2f}" for axis in (0, 1))
        names = "|".join(sorted({simplify(o) for o in others} - {simplify(name), ""}))
        return kind, name, names, *position, key[0], region, district, weight

    areas = [
        area("C", row[4], [row[1]], row[0]) for row in table(folder / "countryInfo.txt")
    ]
    for code, name, ascii_name, _ in table(folder / "admin1CodesASCII.txt"):
        country, region = code.split(".", 1)
        # "Austin, TX": only the United States uses its abbreviations as codes
        others = [ascii_name, region] if country == "US" else [ascii_name]
        areas.append(area("R", name, others, country, region))
    for code, name, ascii_name, _ in table(folder / "admin2Codes.txt"):
        others = [ascii_name, re.sub("^County | (County|Parish)$", "", name)]
        areas.append(area("D", name, others, *code.split(".", 2)))

    towns.sort(key=lambda town: -town[-1])
    lines = ["\t".join(map(str, row)) for row in (*filter(None, areas), *towns)]
    data = ("\n".join(lines) + "\n").encode()
    GAZETTEER.write_bytes(gzip.compress(data, mtime=0))
    print(f"{len(lines):,} places, {GAZETTEER.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
