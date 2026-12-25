import pytest

from gedcom2wiki.gedcom.parser import parse_text
from gedcom2wiki.places import collect_places, simplify, slugs


def tree_with(*places: str):
    records = "".join(
        f"0 @I{i}@ INDI\n1 BIRT\n2 PLAC {place}\n" for i, place in enumerate(places)
    )
    return parse_text(f"0 HEAD\n{records}")


def find(*places: str) -> list[tuple[str, bool] | None]:
    """Return the name and whether it is approximate for each place."""
    found = [place.location for place in collect_places(tree_with(*places)).values()]
    return [(place.name, place.approximate) if place else None for place in found]


def test_simplify():
    assert simplify("St. Étienne-du-Rouvray") == "saint etienne du rouvray"
    assert simplify("O'Fallon_(Straße)") == "ofallon strasse"


@pytest.mark.parametrize(
    ("place", "name"),
    [
        ("Paris, France", "Paris, Île-de-France, France"),
        ("Paris, TX, USA", "Paris, Texas, United States"),
        ("Paris, Lamar, Texas, USA", "Paris, Texas, United States"),
        ("12 Mill Lane, Windsor, Berks., England", "Windsor, England, United Kingdom"),
        ("Windsor, Ontario, Canada", "Windsor, Ontario, Canada"),
        ("Cologne, West Germany", "Köln, North Rhine-Westphalia, Germany"),
        ("Berlin", "Berlin, State of Berlin, Germany"),
        ("Prag, Bohemia", "Prague, Czechia"),
        ("Leeds, Yorkshire, England", "Leeds, England, United Kingdom"),
        ("Colombe, near Paris, France", "Paris, Île-de-France, France"),
        ("near St. Denis, France", "Saint-Denis, Île-de-France, France"),
    ],
)
def test_towns(place, name):
    [found] = find(place)
    assert found is not None
    assert found[0] == name


def test_the_trees_countries_decide_between_namesakes():
    assert (
        find("Perth", "York, England", "Leeds, England")[0]
        != (find("Perth", "Sydney, Australia", "Hobart, Australia")[0])
    )


@pytest.mark.parametrize(
    ("place", "name"),
    [
        ("Texas, USA", "Texas, United States"),
        ("Holland", "The Netherlands"),
        ("Nowhere Farm, Kansas, USA", "Kansas, United States"),
        ("Windsor Castle, England", "Windsor, England, United Kingdom"),
        ("Leghorn", "Livorno, Tuscany, Italy"),
        ("Windsor, Castle, England", "Windsor, England, United Kingdom"),
    ],
)
def test_approximate_places(place, name):
    assert find(place) == [(name, True)]


def test_places_that_cannot_be_found():
    assert find("Xyzzy", "Palace", "at sea") == [None, None, None]


def test_positions_in_the_file_come_first():
    tree = parse_text(
        "0 HEAD\n0 @I1@ INDI\n1 BIRT\n2 PLAC Paris, France\n"
        "3 MAP\n4 LATI N18.15\n4 LONG W65.77\n"
        "1 DEAT\n2 PLAC Lyon\n3 MAP\n4 LATI N181\n4 LONG E4"
    )
    paris, lyon = collect_places(tree).values()
    assert paris.location is not None and lyon.location is not None
    assert (paris.location.lat, paris.location.lon) == (18.15, -65.77)
    assert lyon.location.name.startswith("Lyon")  # that latitude is impossible


def test_events_at_the_same_place_are_together():
    places = collect_places(tree_with("Paris, France", "PARIS,France", "Rome"))
    assert [len(place.events) for place in places.values()] == [2, 1]


def test_page_names_differ_even_without_case():
    names = {"a": "St. Ives", "b": "ST IVES", "c": "Санкт", "d": "!", "e": "x" * 300}
    pages = slugs(names)
    assert pages["a"] == "saint-ives"
    assert pages["b"] == "saint-ives-2"
    assert pages["c"] != pages["d"]
    assert len({page.casefold() for page in pages.values()}) == len(names)
    assert max(map(len, pages.values())) <= 80
