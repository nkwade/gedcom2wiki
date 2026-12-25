"""Read a GEDCOM file into a FamilyTree."""

import codecs
import html
import logging
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

from gedcom2wiki.gedcom.model import Fact, FamilyTree
from gedcom2wiki.gedcom.tags import GedcomTag

log = logging.getLogger(__name__)

# level, optional record ID, tag, optional value: "0 @I1@ INDI" or "2 DATE 1 JAN 1900"
LINE = re.compile(r"\s*(\d{1,2})\s+(?:(@[^@\s]+@)\s+)?([A-Z0-9_]+)(?:\s(.*))?$")

# MyHeritage wraps long values by bytes, which can cut a UTF-8 character in two:
# its first bytes, the line break and CONC tag, then the rest of its bytes
SPLIT_CHARACTER = re.compile(
    rb"([\xc2-\xf4][\x80-\xbf]{0,2})((?:\r\n|\n|\r)\s*\d{1,2}\s+CONC )([\x80-\xbf]+)"
)


class GedcomError(ValueError):
    """The file has no GEDCOM records in it."""


def parse(path: Path) -> FamilyTree:
    tree = parse_text(decode(path.read_bytes()))
    log.info(
        "Parsed %d people, %d families and %d sources",
        len(tree.persons),
        len(tree.families),
        len(tree.sources),
    )
    return tree


def parse_text(text: str) -> FamilyTree:
    # Not splitlines(), which also splits on characters that may appear in a value
    records = _build_records(re.split(r"\r\n|\n|\r", text))
    if not records:
        raise GedcomError("No GEDCOM records found")
    return FamilyTree.from_records(records)


def decode(data: bytes) -> str:
    """Decode by byte-order mark, then as UTF-8, then as Windows-1252."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16")
    try:
        return SPLIT_CHARACTER.sub(rb"\1\3\2", data).decode("utf-8-sig")
    except UnicodeDecodeError:
        log.warning("The file is not UTF-8; reading it as Windows-1252")
        return data.decode("cp1252", errors="replace")


def _build_records(lines: Iterable[str]) -> list[Fact]:
    records: list[Fact] = []
    facts: list[Fact] = []
    stack: list[Fact] = []  # the current line's ancestors, outermost first
    unknown_tags: Counter[str] = Counter()

    for line in lines:
        match = LINE.match(line)
        # A level can only go one deeper than the line above, so "12 MEN" is just text
        if not match or int(match[1]) > (stack[-1].level + 1 if stack else 0):
            if stack and line.strip():  # a line break inside the previous value
                stack[-1].value += f"\n{line.strip()}"
            continue

        level, record_id, tag_name, value = match.groups(default="")
        if tag_name in ("CONC", "CONT"):
            # Both extend their parent, which is the last line above them
            if stack:
                stack[-1].value += ("\n" if tag_name == "CONT" else "") + value
            continue

        tag = GedcomTag.parse(tag_name)
        if tag is GedcomTag.OTHER:
            unknown_tags[tag_name] += 1
        fact = Fact(int(level), tag, record_id or value)
        while stack and fact.level <= stack[-1].level:
            stack.pop()
        if stack:
            stack[-1].sub_facts.append(fact)
        else:
            records.append(fact)
        stack.append(fact)
        facts.append(fact)

    for fact in facts:  # only now, as CONC lines rely on trailing spaces
        text = html.unescape(fact.value)  # some programs export "Smith &amp; Sons"
        fact.value = "\n".join(" ".join(v.split()) for v in text.split("\n"))

    if unknown_tags:
        log.info("Unknown tags, shown as 'Other': %s", dict(unknown_tags.most_common()))
    return records
