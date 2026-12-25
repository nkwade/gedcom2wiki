import pytest

from gedcom2wiki.gazetteer import Finder, simplify
from gedcom2wiki.gedcom.parser import parse_text
from gedcom2wiki.places import collect_places, slugs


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


AMERICAN = [
    # Never a namesake in another state
    ("Cedar Creek, Delaware Co., Pa., USA", "Delaware County, Pennsylvania", True),
    ("Cedar Creek, Delaware, PA, USA", "Delaware County, Pennsylvania", True),
    ("Lakeside, Nevada, Arkansas, USA", "Nevada County, Arkansas", True),
    ("Lakeside, Lycoming, Pennsylvania, USA", "Lycoming County, Pennsylvania", True),
    ("Washington, Delaware Co., Pennsylvania", "Delaware County, Pennsylvania", True),
    ("Chester City, Pennsylvania, USA", "Chester, Pennsylvania", False),
    ("Washington, D.C.", "Washington, District of Columbia", False),
    # No commas, or in an odd order
    ("Erie PA", "Erie, Pennsylvania", False),
    ("12 Avenue C Erie PA 16501", "Erie, Pennsylvania", False),
    ("Allentown, PA Nursing Home", "Allentown, Pennsylvania", False),
    ("Lancaster PA, Trinity Church", "Lancaster, Pennsylvania", False),
    ("12 Elm CT, Erie, PA", "Erie, Pennsylvania", False),
    ("Bucks Bristol Twp, Pennsylvania, USA", "Bristol, Pennsylvania", True),
    ("Chester City Delaware, Pennsylvania", "Chester, Pennsylvania", False),
    # A town, county and state of the same name
    ("New York, New York, USA", "New York City, New York", False),
    ("New York, USA", "New York", True),
    ("Lycoming, Pennsylvania, USA", "Lycoming County, Pennsylvania", True),
    ("Erie, Erie, Pennsylvania", "Erie, Pennsylvania", False),
    ("Canton, St Lawrence Cty, N.Y.", "Canton, New York", False),
]


EUROPEAN = [
    ("Tuam, Galway, Ireland", "Tuam, Connacht, Ireland", False),
    ("Nowhere, Galway, Ireland", "Galway, Connacht, Ireland", True),
    ("Ireland, United Kingdom", "Ireland", True),
    ("Co. Sligo, Ireland", "Sligo, Connacht, Ireland", True),
    ("Armagh, Ireland", "Armagh, Northern Ireland, United Kingdom", False),
    ("Kingstown, Ireland", "Dún Laoghaire, Leinster, Ireland", False),
    # Borders have changed
    ("Minden, Saxony, Germany", "Minden, North Rhine-Westphalia, Germany", True),
    ("Nancy, Lorraine", "Nancy, Grand Est, France", False),
    # A comma where the line was wrapped
    (
        "St Germain-en-, Laye, France",
        "Saint-Germain-en-Laye, Île-de-France, France",
        False,
    ),
    ("Tower of London, London, England", "London, England, United Kingdom", False),
]


@pytest.fixture(scope="module")
def finder() -> Finder:
    return Finder([place for place, *_ in AMERICAN + EUROPEAN])


@pytest.mark.parametrize(("place", "name", "approximate"), AMERICAN)
def test_american_places(finder, place, name, approximate):
    assert finder.find(place).name == f"{name}, United States"
    assert finder.find(place).approximate == approximate


@pytest.mark.parametrize(("place", "name", "approximate"), EUROPEAN)
def test_european_places(finder, place, name, approximate):
    assert finder.find(place).name == name
    assert finder.find(place).approximate == approximate


def test_places_that_cannot_be_found():
    assert find("Xyzzy", "Palace", "at sea", "born 1910?") == [None] * 4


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
