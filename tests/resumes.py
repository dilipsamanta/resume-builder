"""Builds the fictional test resumes. Every person and company here is made up.

Run directly to write them all to a folder:  python tests/resumes.py FOLDER
"""

import sys
from pathlib import Path

import docx
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor

ACME = [
    "Led a team of five building the billing platform.",
    "Cut deployment time from two hours to ten minutes with Kubernetes.",
]
BOREAL = ["Built internal reporting tools in Python."]


def contact(target):
    target.add_paragraph("Jordan Rivers")
    line = target.add_paragraph("12 Elm Street, Springfield | +1 555 010 0199 | ")
    add_link(line, "jordan@example.com", "mailto:jordan@example.com")


def add_link(paragraph, text, url):
    link = OxmlElement("w:hyperlink")
    link.set(qn("r:id"), paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True))
    link.append(paragraph.add_run(text)._r)
    paragraph._p.append(link)


def job(target, heading, bullets):
    target.add_paragraph().add_run(heading).bold = True
    for bullet in bullets:
        target.add_paragraph(bullet, style="List Bullet")


def experience(target):
    target.add_paragraph("Experience", style="Heading 1")
    job(target, "Senior Engineer, Acme Rockets, Springfield\tMar 2020 - Present", ACME)
    job(target, "Engineer, Boreal Software, Shelbyville\tJun 2016 - Feb 2020", BOREAL)


def skills(target):
    target.add_paragraph("Skills", style="Heading 1")
    target.add_paragraph("Python, SQL, Docker, C++")


def simple():
    d = docx.Document()
    contact(d)
    experience(d)
    skills(d)
    return d


def two_column_table():
    d = docx.Document()
    left, right = d.add_table(rows=1, cols=2).rows[0].cells
    contact(left)
    skills(left)
    experience(right)
    return d


def contact_in_header():
    d = docx.Document()
    contact(d.sections[0].header)
    d.sections[0].footer.add_paragraph("References available from Jordan Rivers")
    experience(d)
    skills(d)
    return d


def contact_in_text_box():
    """The box is stored twice, for new and old Word, as Word itself does."""
    d = docx.Document()
    content = (
        "<w:txbxContent><w:p><w:r><w:t>Jordan Rivers</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>+1 555 010 0199</w:t></w:r></w:p></w:txbxContent>"
    )
    d.add_paragraph("Curriculum Vitae").add_run()._r.append(parse_xml(
        '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
        'xmlns:v="urn:schemas-microsoft-com:vml">'
        f'<mc:Choice Requires="wps"><w:drawing><wps:txbx>{content}</wps:txbx></w:drawing></mc:Choice>'
        f"<mc:Fallback><w:pict><v:textbox>{content}</v:textbox></w:pict></mc:Fallback>"
        "</mc:AlternateContent>"
    ))
    experience(d)
    skills(d)
    return d


def bold_labels():
    d = docx.Document()
    contact(d)
    experience(d)
    d.add_paragraph("Technical Skills", style="Heading 1")
    for label, items in (("Languages: ", "Python, C++"), ("Cloud: ", "AWS, Docker")):
        line = d.add_paragraph()
        line.add_run(label).bold = True
        # Word often splits one phrase into several runs.
        for piece in (items[:4], items[4:]):
            line.add_run(piece)
    return d


def skills_table():
    d = docx.Document()
    contact(d)
    experience(d)
    d.add_paragraph("Skills", style="Heading 1")
    table = d.add_table(rows=0, cols=2)
    for label, items in (("Languages", "Python, SQL"), ("Tools", "Docker, Git")):
        cells = table.add_row().cells
        cells[0].text, cells[1].text = label, items
    return d


def several_titles():
    d = docx.Document()
    contact(d)
    d.add_paragraph("Experience", style="Heading 1")
    d.add_paragraph("Acme Rockets, Springfield")
    job(d, "Engineering Manager\tMar 2022 - Present", ["Manages two teams."])
    job(d, "Senior Engineer\tJan 2019 - Mar 2022", ACME)
    skills(d)
    return d


def year_only():
    d = docx.Document()
    contact(d)
    d.add_paragraph("Experience", style="Heading 1")
    job(d, "Senior Engineer, Acme Rockets, Springfield\t2020 - Present", ACME)
    job(d, "Engineer, Boreal Software, Shelbyville\t2016 - 2020", BOREAL)
    skills(d)
    return d


def no_skills_section():
    d = docx.Document()
    contact(d)
    experience(d)
    return d


def non_english_name():
    d = docx.Document()
    d.add_paragraph("山田 太郎 (Taro Yamada)")
    d.add_paragraph("東京都千代田区 | +81 90 0000 0000 | taro@example.jp")
    experience(d)
    skills(d)
    return d


def skills_bullets():
    d = docx.Document()
    contact(d)
    experience(d)
    d.add_paragraph("Skills", style="Heading 1")
    for name in ("Python", "SQL", "Docker"):
        d.add_paragraph(name, style="List Bullet")
    return d


def skills_tabs():
    """Columns made with tabs, and more text after the skills."""
    d = docx.Document()
    contact(d)
    d.add_paragraph("Skills", style="Heading 1")
    d.add_paragraph("Python\tSQL\tDocker")
    d.add_paragraph("Git\tLinux\tC++")
    experience(d)
    return d


def skills_in_text_box():
    d = docx.Document()
    contact(d)
    content = (
        '<w:txbxContent><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>Skills</w:t></w:r></w:p>'
        '<w:p><w:r><w:rPr><w:color w:val="1F4E79"/></w:rPr><w:t>Python, SQL, Docker</w:t></w:r></w:p></w:txbxContent>'
    )
    d.add_paragraph().add_run()._r.append(parse_xml(
        '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
        'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape" '
        'xmlns:v="urn:schemas-microsoft-com:vml">'
        f'<mc:Choice Requires="wps"><w:drawing><wps:txbx>{content}</wps:txbx></w:drawing></mc:Choice>'
        f"<mc:Fallback><w:pict><v:textbox>{content}</v:textbox></w:pict></mc:Fallback>"
        "</mc:AlternateContent>"
    ))
    experience(d)
    return d


def skills_with_link():
    d = docx.Document()
    contact(d)
    experience(d)
    d.add_paragraph("Skills", style="Heading 1")
    add_link(d.add_paragraph("Python, SQL, "), "Docker", "https://example.com/docker")
    return d


def designed():
    """Colours, fonts and spacing, with one skill picked out in bold."""
    d = docx.Document()
    d.styles["Normal"].font.name, d.styles["Normal"].font.size = "Georgia", Pt(10.5)
    contact(d)
    name = d.paragraphs[0].runs[0].font
    name.size, name.bold, name.color.rgb = Pt(24), True, RGBColor(0x1F, 0x4E, 0x79)
    d.add_paragraph("Summary", style="Heading 1")
    d.add_paragraph("Engineer who enjoys making slow things fast.")
    d.add_paragraph("Core Skills", style="Heading 1")
    for label, items in (("Languages: ", ("Python", ", SQL, C++")), ("Platforms: ", ("Docker", ", Linux, Git"))):
        line = d.add_paragraph()
        line.paragraph_format.space_after = Pt(2)
        for text, bold, colour in ((label, True, RGBColor(0x1F, 0x4E, 0x79)), (items[0], True, None), (items[1], None, None)):
            run = line.add_run(text)
            run.bold, run.font.size = bold, Pt(10)
            if colour:
                run.font.color.rgb = colour
    experience(d)
    d.add_paragraph("Education", style="Heading 1")
    d.add_paragraph("BSc Computer Science, Springfield University, 2016")
    return d


ALL = [simple, two_column_table, contact_in_header, contact_in_text_box, bold_labels,
       skills_table, several_titles, year_only, no_skills_section, non_english_name,
       skills_bullets, skills_tabs, skills_in_text_box, skills_with_link, designed]


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    for build in ALL:
        build().save(folder / f"{build.__name__}.docx")
