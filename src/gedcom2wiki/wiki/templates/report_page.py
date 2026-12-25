from gedcom2wiki.gedcom.model import FamilyTree
from gedcom2wiki.validation import Category, Issue
from gedcom2wiki.wiki.templates.base_html import html_page


def render_report_page(
    issues: dict[Category, list[Issue]], family_tree: FamilyTree
) -> str:
    """Render the validation report, linking the people and families involved."""

    def item(issue: Issue) -> str:
        links = [
            f'<a href="./persons/{i}.html">{family_tree.persons[i].display_name}</a>'
            for i in issue.persons
        ] + [
            f'<a href="./families/{i}.html">Family of {family_tree.families[i].name}</a>'
            for i in issue.families
        ]
        return f"<li>{', '.join(links)} {issue.message}</li>"

    content = "<h1>Data Validation Report</h1>"
    for category, found in issues.items():
        content += f"<h2>{category}</h2><ul>{''.join(map(item, found))}</ul>"
    if not issues:
        content += "<p>No issues found in the family tree!</p>"
    return html_page("Data Validation Report", content, depth=0)
