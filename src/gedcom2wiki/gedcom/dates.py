"""Helpers for GEDCOM date strings such as "ABT 12 JAN 1850"."""

import re


def extract_year(date: str | None) -> int | None:
    match = re.search(r"\d{4}", date or "")
    return int(match.group()) if match else None
