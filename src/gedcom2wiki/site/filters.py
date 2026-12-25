"""Turn model values into the text, HTML and URLs used by the templates."""

import html
import re
import unicodedata
from urllib.parse import quote, urlsplit

import nh3
from markupsafe import Markup, escape

from gedcom2wiki.gedcom.dates import extract_year
from gedcom2wiki.gedcom.model import Person

# No images or scripts: opening a page must never contact another server
NOTE_TAGS = {
    *("a", "b", "blockquote", "br", "div", "em", "h1", "h2", "h3", "h4", "h5", "h6"),
    *("hr", "i", "li", "ol", "p", "pre", "span", "strong", "sub", "sup", "table"),
    *("tbody", "td", "th", "thead", "tr", "u", "ul"),
}
HTML_TAG = re.compile(rf"</?(?:{'|'.join(sorted(NOTE_TAGS))}|img)\b[^>]*>", re.I)


def file_name(xref_id: str) -> str:
    """Return a safe file name for a record. search.js has the same rule."""
    safe = re.sub(r"[^A-Za-z0-9_@.-]", lambda c: f"-{ord(c[0]):x}-", xref_id)
    return f"{safe}.html"


def page_url(folder: str, xref_id: str) -> str:
    """Return the URL of a record's page, relative to the site's root."""
    return f"{folder}/{quote(file_name(xref_id), safe='@')}"


def years(person: Person) -> str:
    """Return a short lifespan: a range of years, "b. 1819" or "d. 1901"."""
    birth, death = extract_year(person.birth_date), extract_year(person.death_date)
    if birth and death:
        return f"{birth}–{death}"  # noqa: RUF001 (an en dash is right for a range)
    if birth:
        return f"b. {birth}"
    return f"d. {death}" if death else ""


def slug(text: str) -> str:
    """Return an ID for a heading."""
    return "-".join(re.findall(r"[a-z0-9]+", text.casefold()))


def marked_surname(person: Person) -> Markup:
    """Return the name with the surname in bold."""
    name, surname = person.display_name, person.surname
    if not surname or not name.endswith(f" {surname}"):
        return escape(name)
    return Markup("{} <b>{}</b>").format(name.removesuffix(surname).rstrip(), surname)


def rich_text(value: str) -> Markup:
    """Format a note, keeping simple HTML that some programs put in them."""
    text = html.unescape(value)
    if HTML_TAG.search(text):
        clean = nh3.clean(text, tags=NOTE_TAGS, attribute_filter=_keep_attribute)
        return Markup('<div class="note">{}</div>').format(Markup(clean))
    return Markup('<div class="note plain">{}</div>').format(escape(text))


def _keep_attribute(_tag: str, name: str, value: str) -> str | None:
    """Drop links relative to the website the note was written on."""
    return None if name == "href" and not urlsplit(value).scheme else value


def initial(name: str) -> str:
    """Return the letter a name is listed under, ignoring accents.

    People without a name are listed by ID, such as "@I1@", and go under "#".
    """
    if name.startswith("@"):
        return "#"
    for char in unicodedata.normalize("NFKD", name):
        if char.isalnum():
            return char.upper() if char.isalpha() else "#"
    return "#"
