import pytest

from gedcom2wiki.gedcom.dates import age_between, date_phrase, format_date, sort_key


@pytest.mark.parametrize(
    ("date", "text"),
    [
        ("24 MAY 1819", "24 May 1819"),
        ("2 apr 742", "2 April 742"),
        ("MAY 1819", "May 1819"),
        ("10 JAN", "10 January"),
        ("1819", "1819"),
        ("12 MAR 1637/1638", "12 March 1637/1638"),
        ("44 B.C.", "44 BC"),
        ("ABT 1850", "about 1850"),
        ("EST 3 MAR 1850", "about 3 March 1850"),
        ("BEF MAY 1850", "before May 1850"),
        ("AFT 1850", "after 1850"),
        ("BET 1840 AND 1 JAN 1845", "between 1840 and 1 January 1845"),
        ("FROM 1840 TO 1845", "1840 to 1845"),
        ("FROM 1840", "from 1840"),
        ("TO 1840", "until 1840"),
        ("INT 1840 (about harvest)", "1840"),
        ("(Easter Sunday)", "Easter Sunday"),
        ("@#DJULIAN@ 5 MAR 1700", "5 March 1700"),
        ("sometime in 1850", "sometime in 1850"),
        ("45 MAY 1819", "45 MAY 1819"),
        ("5/6/1850", "5/6/1850"),
        ("", ""),
        (None, ""),
    ],
)
def test_format_date(date, text):
    assert format_date(date) == text


def test_date_phrase():
    assert date_phrase("24 MAY 1819") == "on 24 May 1819"
    assert date_phrase("MAY 1819") == "in May 1819"
    assert date_phrase("ABT 1850") == "about 1850"


def test_sort_key():
    dates = ["1850", "JAN 1850", "2 JAN 1850", "1 FEB 1850", "1851"]
    assert sorted(reversed(dates), key=sort_key) == dates


def test_age():
    assert age_between("24 MAY 1819", "10 FEB 1840") == "20"
    assert age_between("24 MAY 1819", "24 MAY 1840") == "21"
    assert age_between("1819", "10 FEB 1840") == "about 21"
    assert age_between("24 MAY 1819", "1 JUN 1819") == "under 1"
    assert age_between("24 MAY 1819", "1 JAN 1819") is None
    assert age_between("24 MAY 1819", "1800") is None
    assert age_between(None, "1800") is None
