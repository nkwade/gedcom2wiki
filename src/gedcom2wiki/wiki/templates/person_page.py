import html as html_package
import os
from collections import deque

from markupsafe import Markup

from gedcom2wiki.gedcom.model import Fact, FamilyTree, Person
from gedcom2wiki.gedcom.tags import GedcomTag
from gedcom2wiki.timeline import life_periods
from gedcom2wiki.wiki.templates.base_html import html_page


def build_fact_adjacency_bfs(
    root_fact: Fact,
) -> tuple[dict[int, Fact], dict[int, list[int]]]:
    """
    Use BFS to collect every Fact reachable from 'root_fact' and build an adjacency map
    of parent_fact_id -> [child_fact_ids].

    :param root_fact: The top-level Fact for which we want to gather subfacts.
    :return: (facts_map, adjacency_map) where:
             - facts_map is fact_id -> Fact object
             - adjacency_map is fact_id -> list of child_fact_ids
    """
    queue = deque([root_fact])
    facts_map: dict[int, Fact] = {}
    adjacency_map: dict[int, list[int]] = {}

    while queue:
        current = queue.popleft()
        current_id = id(current)

        # If we have already visited this fact, skip it
        if current_id in facts_map:
            continue

        # Record the fact
        facts_map[current_id] = current
        adjacency_map[current_id] = []

        # Enqueue all subfacts
        for sfact in current.sub_facts:
            sfact_id = id(sfact)
            adjacency_map[current_id].append(sfact_id)
            queue.append(sfact)

    return facts_map, adjacency_map


def _path_to_url(path: str) -> str:
    """Convert OS path to URL format with forward slashes"""
    return path.replace(os.sep, "/")


def render_fact_li_bfs(root_fact: Fact, family_tree: FamilyTree) -> str:
    """
    Returns a nested <ul><li>...</li></ul> string for 'root_fact'
    and all subfacts, using BFS under the hood to gather them.
    """
    facts_map, adjacency_map = build_fact_adjacency_bfs(root_fact)

    def build_html(fact_id: int) -> str:
        fact = facts_map[fact_id]

        # Handle different fact types
        if fact.tag == GedcomTag.SOUR:
            # Handle source references like @S500010@
            source_id = fact.value
            if source_id in family_tree.sources:
                source = family_tree.sources[source_id]
                href = _path_to_url(os.path.join("..", "sources", f"{source_id}.html"))
                value_text = f'<a href="{href}">{source.display_name}</a>'
            else:
                value_text = fact.value
        elif fact.tag == GedcomTag.TEXT or fact.tag == GedcomTag.NOTE:
            # Double unescape text content and mark as safe HTML
            unescaped = html_package.unescape(html_package.unescape(fact.value))
            value_text = str(Markup(unescaped))
        else:
            value_text = html_package.unescape(fact.value)

        html = f"<li>{fact.tag.value}: {value_text}"

        children = adjacency_map.get(fact_id, [])
        if children:
            html += "<ul>"
            for child_id in children:
                html += build_html(child_id)
            html += "</ul>"

        html += "</li>"
        return html

    root_id = id(root_fact)
    return f"<ul>{build_html(root_id)}</ul>"


def render_person_page(
    family_tree: FamilyTree, person: Person, use_llm: bool = False
) -> str:
    image_paths = [f"{person.xref_id}_{i}.png" for i in range(len(person.photo_urls))]

    name = person.name if person.name else person.xref_id
    sex = person.sex.value if person.sex else "Unknown"
    birth = person.birth_date if person.birth_date else "Unknown"
    death = person.death if person.death else "Present"

    fams = person.fams
    famc = person.famc

    families_section = "<h2>Associated Families</h2>"
    if fams or famc:
        families_section += "<table>"
        families_section += "<tr><th>Relationship</th><th>Family</th></tr>"
        for fam_id in fams:
            if fam_id in family_tree.families:
                href = _path_to_url(os.path.join("..", "families", f"{fam_id}.html"))
                families_section += (
                    f'<tr><td>Spouse</td><td><a href="{href}">'
                    f"{family_tree.families[fam_id].name}</a></td></tr>"
                )
        for fam_id in famc:
            if fam_id in family_tree.families:
                href = _path_to_url(os.path.join("..", "families", f"{fam_id}.html"))
                families_section += (
                    f'<tr><td>Child</td><td><a href="{href}">'
                    f"{family_tree.families[fam_id].name}</a></td></tr>"
                )
        families_section += "</table>"
    else:
        families_section += "<p>No associated families found.</p>"

    basic_info = f"""
    <table>
        <tr><th>Name</th><td>{name}</td></tr>
        <tr><th>Sex</th><td>{sex}</td></tr>
        <tr><th>Birth</th><td>{birth}</td></tr>
        <tr><th>Death</th><td>{death}</td></tr>
    </table>
    """

    facts_section = ""
    for period in life_periods(person):
        years = f" ({period.years[0]} - {period.years[1]})" if period.years else ""
        facts_section += f"<h3>{period.title}{years}</h3><ul class='facts'>"
        for f in period.facts:
            facts_section += render_fact_li_bfs(f, family_tree)
        facts_section += "</ul>"
    if facts_section:
        facts_section = "<h2>All Facts</h2>" + facts_section

    image_html = ""
    if image_paths:
        first_image_src = _path_to_url(os.path.join("..", "assets", image_paths[0]))
        image_html = f'<img src="{first_image_src}" alt="{name}" style="max-width:200px; height:auto; border:1px solid #ccc; padding:5px; margin-top:1em;" />'

    info_section = f"""
    <div class="info-panel">
        <h2>Basic Information</h2>
        <div class="info-content">
            <div class="info-table">
                {basic_info}
            </div>
            {image_html}
        </div>
    </div>
    """

    gallery_section = ""
    if image_paths:
        gallery_section = (
            "<h2>Gallery</h2><div style='display:flex; flex-wrap:wrap; gap:1em;'>"
        )
        for img_file in image_paths:
            img_src = _path_to_url(os.path.join("..", "assets", img_file))
            gallery_section += f'<div><img src="{img_src}" alt="{name}" style="max-width:200px; height:auto; border:1px solid #ccc; padding:5px;"/></div>'
        gallery_section += "</div>"

    bio_section = ""
    if use_llm:
        from gedcom2wiki.biography import generate_bio

        bio = generate_bio(person, family_tree, "llama3.1:8b")
        bio_section = f"<h2>Biography</h2><p>{bio}</p>"

    content = f"""
    <h1>{name}</h1>
    {info_section}
    {families_section}
    {bio_section}
    {facts_section}
    {gallery_section}
    <div style="clear:both;"></div>
    """

    missing_citations = []
    facts_needing_citations = [
        GedcomTag.BIRT,
        GedcomTag.DEAT,
        GedcomTag.MARR,
    ]
    for fact in person.facts:
        if (
            not any(sub.tag == GedcomTag.SOUR for sub in fact.sub_facts)
            and fact.tag in facts_needing_citations
        ):
            missing_citations.append(fact)

    if missing_citations:
        content += "<h2>Missing Source Citation</h2><ul>"
        for fact in missing_citations:
            content += f"<li>{fact.tag.value}</li>"
        content += "</ul>"

    return html_page(name, content, depth=1)
