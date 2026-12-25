"""Write biographies with a local LLM served by Ollama."""

import logging

import ollama

from gedcom2wiki.gedcom.model import FamilyTree, Person
from gedcom2wiki.gedcom.tags import GedcomTag
from gedcom2wiki.timeline import life_periods

log = logging.getLogger(__name__)


class BiographyError(RuntimeError):
    """Ollama is not running, or the model is not available."""


PROMPT = """You are a professional genealogist and biographer. Your task is to write a
comprehensive but concise biography based on genealogical records. Follow these guidelines:

1. Write in a formal, professional tone
2. Present information chronologically from earliest to latest
3. Focus on key life events: birth, marriage, children, occupation, death
4. Mention family relationships and their significance
5. Use dates and locations when available
6. Avoid speculation unless clearly marked as such
7. Keep the biography factual and objective
8. Write in third person narrative style
9. Aim for 2-3 paragraphs of content
10. Start with birth and early life, then cover adult life and accomplishments
11. End with information about death if applicable
12. Use transitional phrases to connect different life events
13. Write plain text only, without a title or Markdown formatting
14. Never state that someone is living unless the facts say so

Here are the facts about the subject:

{context}

Please write a biography based on these facts:"""

# Already covered by the summary at the top of the context
SUMMARY_TAGS = (GedcomTag.SEX, GedcomTag.NAME, GedcomTag.BIRT, GedcomTag.DEAT)


def gather_context(person: Person, tree: FamilyTree) -> str:
    """Describe a person, their life events and their relatives as plain text."""

    def name_of(person_id: str) -> str:
        return tree.persons[person_id].name or "Unknown"

    death = person.death_date or (
        "Deceased, date unknown" if person.is_deceased else "Not recorded"
    )
    lines = [
        f"Subject: {person.name or 'Unknown'}",
        f"Sex: {person.sex.value if person.sex else 'Unknown'}",
        f"Birth: {person.birth_date or 'Unknown'}",
        f"Death: {death}",
    ]

    for period in life_periods(person, skip=SUMMARY_TAGS):
        lines.append(f"\n{period.title}:")
        for fact in period.facts:
            details = [d for d in (fact.value, fact.date, fact.place) if d]
            lines.append(f"{fact.tag.value}: {', '.join(details)}")

    for family_id in person.famc:
        family = tree.families[family_id]
        lines.append("\nChildhood Family:")
        if family.husb in tree.persons:
            lines.append(f"Father: {name_of(family.husb)}")
        if family.wife in tree.persons:
            lines.append(f"Mother: {name_of(family.wife)}")
        siblings = [
            c for c in family.children if c != person.xref_id and c in tree.persons
        ]
        if siblings:
            lines += ["Siblings:", *(f"- {name_of(s)}" for s in siblings)]

    for family_id in person.fams:
        family = tree.families[family_id]
        lines.append("\nFamily as Adult:")
        for role, spouse in (("Husband", family.husb), ("Wife", family.wife)):
            if spouse in tree.persons and spouse != person.xref_id:
                lines.append(f"{role}: {name_of(spouse)}")
        children = [c for c in family.children if c in tree.persons]
        if children:
            lines += ["Children:", *(f"- {name_of(c)}" for c in children)]
        for fact in family.facts:
            if fact.tag is GedcomTag.MARR:
                lines.append("Marriage Details:")
                if fact.date:
                    lines.append(f"Marriage Date: {fact.date}")
                if fact.place:
                    lines.append(f"Marriage Place: {fact.place}")

    return "\n".join(lines)


def prepare(model: str) -> None:
    """Check that Ollama is running and has the model, downloading it if needed."""
    try:
        try:
            ollama.show(model)
        except ollama.ResponseError as error:
            if error.status_code != 404:
                raise
            log.warning("Downloading the model %s; this can take a while", model)
            ollama.pull(model)
    except (ConnectionError, ollama.ResponseError) as error:
        raise BiographyError(f"Cannot use Ollama model {model}: {error}") from error


def generate_bio(person: Person, tree: FamilyTree, model: str) -> str | None:
    """Return a biography, or None if the model could not write one."""
    log.info("Writing a biography for %s", person.display_name)
    prompt = PROMPT.format(context=gather_context(person, tree))
    try:
        return ollama.generate(model=model, prompt=prompt).response or None
    except (ConnectionError, ollama.ResponseError) as error:
        log.warning("No biography for %s: %s", person.display_name, error)
        return None
