"""Read a GEDCOM file into a FamilyTree."""

from pathlib import Path

from gedcom2wiki.gedcom.model import Fact, FamilyTree
from gedcom2wiki.gedcom.tags import GedcomTag

# Level 0 lines put the record's ID before its tag: "0 @I1@ INDI"
RECORD_TAGS = (GedcomTag.FAM, GedcomTag.INDI, GedcomTag.SOUR)


def parse_line(line: str) -> Fact | None:
    parts = line.split()
    if len(parts) < 2 or not parts[0].isdigit():
        return None
    level = int(parts[0])
    if level == 0 and len(parts) >= 3 and GedcomTag.parse(parts[2]) in RECORD_TAGS:
        return Fact(level, GedcomTag.parse(parts[2]), parts[1])
    return Fact(level, GedcomTag.parse(parts[1]), " ".join(parts[2:]))


def parse(path: Path) -> FamilyTree | None:
    lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    lines[0] = "0 HEAD"  # the first line may start with a byte-order mark

    records: list[Fact] = []
    stack: list[Fact] = []  # the current line's ancestors
    for line in lines:
        if not line[:1].isdigit():
            if stack:  # a line break inside the previous value
                stack[-1].value += f" {line.strip()}"
            continue
        fact = parse_line(line)
        if fact is None:
            continue
        if fact.tag is GedcomTag.CONC:
            stack[-1].value += fact.value
            continue
        while stack and fact.level <= stack[-1].level:
            done = stack.pop()
            if done.level == 0:
                records.append(done)
        if stack:
            stack[-1].sub_facts.append(fact)
        stack.append(fact)

    return FamilyTree.from_records(records) if records else None
