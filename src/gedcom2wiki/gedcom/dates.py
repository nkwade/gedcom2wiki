"""Helpers for GEDCOM date strings such as "ABT 12 JAN 1850"."""

import re

# Days have at most two digits, so any longer number is a year
YEAR = re.compile(r"(?<!\d)\d{3,4}(?!\d)")
BEFORE_CHRIST = re.compile(r"\bB\.?\s?C\b", re.IGNORECASE)


def extract_year(date: str | None) -> int | None:
    """Return the first year in a date, or None if there is none after year 99 AD."""
    if not date or BEFORE_CHRIST.search(date):
        return None
    match = YEAR.search(date)
    return int(match.group()) if match else None
