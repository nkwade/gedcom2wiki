"""Helpers for GEDCOM date strings such as "ABT 12 JAN 1850"."""

import re
from dataclasses import dataclass

# Days have at most two digits, so any longer number is a year
YEAR = re.compile(r"(?<!\d)\d{3,4}(?!\d)")
BEFORE_CHRIST = re.compile(r"\bB\.?\s?C\b", re.IGNORECASE)

MONTHS = {
    "JAN": "January",
    "FEB": "February",
    "MAR": "March",
    "APR": "April",
    "MAY": "May",
    "JUN": "June",
    "JUL": "July",
    "AUG": "August",
    "SEP": "September",
    "OCT": "October",
    "NOV": "November",
    "DEC": "December",
}
MONTH_NUMBERS = {name: number for number, name in enumerate(MONTHS, 1)}

# "24 MAY 1819", "MAY 1819", "1819", "12 MAR 1637/38", "10 JAN" or "44 B.C."
CALENDAR_DATE = re.compile(
    rf"(?:(?:(?P<day>\d{{1,2}})\s+)?(?P<month>{'|'.join(MONTHS)})[A-Z]*\.?\s*)?"
    r"(?P<year>\d{1,4}(?:/\d{2,4})?)?\s*(?P<bc>B\.?\s?C\.?(?:E\.?)?)?",
    re.IGNORECASE,
)
CALENDAR_ESCAPE = re.compile(r"@#D([A-Z ]+)@\s*", re.IGNORECASE)
QUALIFIED = re.compile(r"(ABT|ABOUT|CA?|CAL|EST|BEF|AFT|FROM|TO)\.?\s+(.+)", re.I)
RANGE = re.compile(r"(?:BET\.?\s+(.+)\s+AND|FROM\s+(.+)\s+TO)\s+(.+)", re.I)
INTERPRETED = re.compile(r"(?:INT\s+(.+?)\s*)?\((.+)\)", re.I)
QUALIFIERS = {
    **dict.fromkeys(("ABT", "ABOUT", "C", "CA", "CAL", "EST"), "about"),
    "BEF": "before",
    "AFT": "after",
    "FROM": "from",
    "TO": "until",
}


@dataclass(frozen=True, slots=True)
class CalendarDate:
    """A single day, month or year; the parts that are not known are None."""

    year: str | None
    month: int | None
    day: int | None
    bc: bool = False

    def __str__(self) -> str:
        month = list(MONTHS.values())[self.month - 1] if self.month else None
        parts = (self.day, month, self.year, "BC" if self.bc else None)
        return " ".join(str(part) for part in parts if part)


def extract_year(date: str | None) -> int | None:
    """Return the first year in a date, or None if there is none after year 99 AD."""
    if not date or BEFORE_CHRIST.search(date):
        return None
    match = YEAR.search(date)
    return int(match.group()) if match else None


def parse_date(date: str | None) -> CalendarDate | None:
    """Read an exact date; ranges, estimates and free text are None."""
    text = CALENDAR_ESCAPE.sub("", date or "").strip()
    match = CALENDAR_DATE.fullmatch(text)
    if not text or not match or not (match["month"] or match["year"]):
        return None
    month = MONTH_NUMBERS[match["month"].upper()] if match["month"] else None
    day = int(match["day"]) if match["day"] else None
    if day is not None and not 1 <= day <= 31:
        return None
    return CalendarDate(match["year"], month, day, bool(match["bc"]))


def format_date(date: str | None) -> str:
    """Write a date for reading: "ABT 1850" is "about 1850".

    Anything that is not in GEDCOM's format is returned unchanged.
    """
    text = (date or "").strip()
    if exact := parse_date(text):
        return str(exact)
    if match := INTERPRETED.fullmatch(text):
        return format_date(match[1]) if match[1] else match[2]
    if match := RANGE.fullmatch(text):
        first, last = format_date(match[1] or match[2]), format_date(match[3])
        return f"between {first} and {last}" if match[1] else f"{first} to {last}"
    if match := QUALIFIED.fullmatch(text):
        return f"{QUALIFIERS[match[1].upper()]} {format_date(match[2])}"
    return text


def date_phrase(date: str | None) -> str:
    """Return a date as it reads inside a sentence: "on 24 May 1819", "in 1819"."""
    text = format_date(date)
    exact = parse_date(date)
    if not exact:
        return text
    return f"on {text}" if exact.day else f"in {text}"


def sort_key(date: str | None) -> tuple[int, int, int]:
    """Order dates; less exact ones come before the exact ones in the same year."""
    # The year, then the month and day if the date (or its first part) has them
    text = CALENDAR_ESCAPE.sub("", date or "")
    found = re.search(rf"(?:(\d{{1,2}})\s+)?({'|'.join(MONTHS)})", text, re.I)
    month = MONTH_NUMBERS[found[2].upper()] if found else 0
    day = int(found[1]) if found and found[1] else 0
    return extract_year(date) or 0, month, day


def undated_last(date: str | None) -> tuple[bool, tuple[int, int, int]]:
    """Order dates as sort_key does, but put those without a year at the end."""
    return extract_year(date) is None, sort_key(date)


def age_between(start: str | None, end: str | None) -> str | None:
    """Return the age at a date: "20", or "about 20" if either date is not exact."""
    first_year, last_year = extract_year(start), extract_year(end)
    if first_year is None or last_year is None or last_year < first_year:
        return None
    age = last_year - first_year
    first, last = parse_date(start), parse_date(end)
    if first and last and first.day and last.day:
        age -= sort_key(end)[1:] < sort_key(start)[1:]
        if age < 0:
            return None
        return str(age) if age else "under 1"
    return f"about {age}" if age else "under 1"
