"""Make a copy of a Word resume in which only the skills section is different.

    edit_skills.py BASE.docx PLAN.json --profile P.json --match M.json --jd J.json --preview
    edit_skills.py BASE.docx PLAN.json --profile P.json --match M.json --jd J.json --out NEW.docx [--replace]

PLAN.json names paragraphs by their block id from extract_docx.py:

    {
      "schema_version": "1.0",
      "source_sha256": "...",
      "section": {"first": 9, "last": 10},      the skills text, without its heading
      "changes": [
        {"block": 9, "text": "Languages: Python, Go"},          new text for a paragraph
        {"after": 10, "like": 9, "text": "Cloud: AWS"},         new paragraph, formatted like block 9
        {"remove": 10}
      ],
      "approved_removals": [],                  skills the user agreed to drop
      "approved_labels": []                     new category labels the user agreed to
    }

If the resume has no skills section, use "section": {"after": 8} and only "after" changes.

Every skill in the result must come from the old section, from a match decision of
"add" or "reword", or from a skill the user confirmed. Otherwise nothing is written.
All other parts of the file are copied byte for byte.
"""

import argparse
import copy
import io
import re
import zipfile
from collections import Counter
from pathlib import Path

from docx.oxml.ns import qn
from lxml import etree

from _common import ScriptError, read_bytes, read_json, run_main, sha256, term_pattern, tidy, write_bytes
from extract_docx import ALTERNATE, CHARACTERS, FALLBACK, P, TXBX, open_document, read_document

R, T, PPR, RPR, SECT = (qn(f"w:{name}") for name in ("r", "t", "pPr", "rPr", "sectPr"))
TRACKED = {qn(f"w:{name}") for name in ("ins", "del", "moveFrom", "moveTo", "rPrChange", "pPrChange")}
IGNORED = {qn(f"w:{name}") for name in ("proofErr", "bookmarkStart", "bookmarkEnd", "lastRenderedPageBreak")}
XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"
SEPARATORS = re.compile(r"([,;|\t\n•·()\[\]]+|\s+[–—-]\s+)")
LABEL = re.compile(r"^[^:,;|\t\n]{1,60}:(\s+|$)")


class Resume:
    """A resume with its text blocks linked to the XML that holds them."""

    def __init__(self, data):
        document = open_document(data)
        self.data = data
        self.part = str(document.part.partname).lstrip("/")
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            source = package.read(self.part)
        # Parsed here rather than taken from python-docx, which drops some white space.
        self.root = etree.fromstring(source, etree.XMLParser(resolve_entities=False, no_network=True))
        reader, self.warnings = read_document(document, self.root.find(qn("w:body")))
        self.blocks = reader.blocks
        self.elements = dict(zip((b["id"] for b in reader.blocks), reader.elements))
        self.text = {b["id"]: b["text"] for b in reader.blocks}

    def save(self):
        xml = etree.tostring(self.root.getroottree(), xml_declaration=True, encoding="UTF-8", standalone=True)
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.data)) as old, zipfile.ZipFile(out, "w") as new:
            for item in old.infolist():
                new.writestr(item, xml if item.filename == self.part else old.read(item.filename), item.compress_type)
        return out.getvalue()


def key(element):
    return etree.tostring(element, method="c14n") if element is not None else b""


def plain_text(paragraph):
    return "".join(t.text or "" for t in paragraph.iter(T))


def twins(paragraph):
    """Word stores a text box twice. Return this paragraph's copy in the version for old Word."""
    box = next(paragraph.iterancestors(TXBX), None)
    alternate = next(box.iterancestors(ALTERNATE), None) if box is not None else None
    fallback = alternate.find(FALLBACK) if alternate is not None else None
    if fallback is None or fallback in box.iterancestors() or next(fallback.iter(TXBX), None) is None:
        return []
    chosen = next(a for a in box.iterancestors() if a.getparent() is alternate)
    try:
        other = list(fallback.iter(TXBX))[list(chosen.iter(TXBX)).index(box)]
        twin = list(other.iter(P))[list(box.iter(P)).index(paragraph)]
    except IndexError:
        twin = None
    if twin is None or plain_text(twin) != plain_text(paragraph):
        raise ScriptError("The two stored versions of a text box differ, so it cannot be edited safely.")
    return [twin]


# --- Which skills does a text list, and are they allowed? ---

def split_line(text):
    """Return (label or "", [skills]) for one line such as "Cloud: AWS, Docker"."""
    match = LABEL.match(text)
    label = match.group().strip() if match else ""
    rest = text[match.end():] if match else text
    names = (tidy(piece).strip(" .") for piece in SEPARATORS.split(rest)[::2])
    return tidy(label), [name for name in names if name]


def shown_in(texts, name):
    pattern = re.compile(term_pattern(name))
    return any(pattern.search(tidy(text)) for text in texts)


def all_there(texts, name):
    """True if the texts show the name, or each part of "Python and SQL"."""
    return shown_in(texts, name) or all(shown_in(texts, part) for part in re.split(r"\s+(?:and|&)\s+", name))


def compare_skills(old_lines, new_lines, plan, profile, match, jd):
    """Return (errors, summary) for the change from the old section to the new one."""
    wordings = {k["wording"]: [k["wording"], *k["variants"]] for k in jd["keywords"]}
    decided = {e["wording"]: e for e in match["keywords"] if e["decision"] in ("add", "reword")}
    allowed = list(old_lines) + [s["name"] for s in profile["skills"] if s["source"] == "user"]
    for wording in decided:
        allowed += wordings.get(wording, [wording])

    errors, added, moved = [], [], []
    old = [name for line in old_lines for name in split_line(line)[1]]
    new = [name for line in new_lines for name in split_line(line)[1]]
    for name in new:
        if not all_there(allowed, name):
            errors.append(f"'{name}' is not in the old skills section and was not confirmed")
        elif not all_there(old_lines, name):
            added.append(name)
    for name, times in Counter(n.casefold() for n in new).items():
        if times > 1 and times > sum(n.casefold() == name for n in old):
            errors.append(f"'{name}' is listed more than once")

    labels = [split_line(line)[0] for line in old_lines] + [tidy(label) for label in plan.get("approved_labels", [])]
    for line in new_lines:
        label = split_line(line)[0]
        if label and label.rstrip(":").strip() not in {known.rstrip(":").strip() for known in labels}:
            errors.append(f"the category '{label}' is new; keep the original categories or ask the user")

    reworded = {e["skill"]: e["wording"] for e in decided.values() if e["decision"] == "reword"}
    removed, renamed = [], []
    for name in old:
        if all_there(new_lines, name):
            continue
        wording = next((w for skill, w in reworded.items() if shown_in([skill], name) or shown_in([name], skill)), None)
        if wording and shown_in(new_lines, wording):
            renamed.append({"from": name, "to": wording})
        else:
            removed.append(name)
            if tidy(name).casefold() not in {tidy(n).casefold() for n in plan.get("approved_removals", [])}:
                errors.append(f"'{name}' would be removed, but the user has not agreed to that")
    targets = {r["to"].casefold() for r in renamed}
    order = [n.casefold() for n in old]
    kept = [n for n in new if n.casefold() in order]
    if [n.casefold() for n in kept] != [n for n in order if n in {k.casefold() for k in kept}]:
        moved = kept
    return errors, {
        "added": [n for n in added if n.casefold() not in targets],
        "reworded": renamed,
        "removed": removed,
        "new_order": moved,
        "length": {"before": sum(map(len, old_lines)), "after": sum(map(len, new_lines))},
    }


# --- The section ---

def read_plan(path):
    plan = read_json(path, "plan")
    section, changes = plan.get("section"), plan.get("changes")
    shapes = ({"block", "text"}, {"after", "text"}, {"after", "like", "text"}, {"remove"})
    if not isinstance(section, dict) or set(section) not in ({"first", "last"}, {"after"}):
        raise ScriptError('The plan needs a "section" with "first" and "last", or with "after".')
    if not isinstance(changes, list) or not all(isinstance(c, dict) and set(c) in shapes for c in changes):
        raise ScriptError("The plan has a change in an unknown form. See the start of edit_skills.py.")
    numbers = list(section.values()) + [c[k] for c in changes for k in ("block", "after", "like", "remove") if k in c]
    if not all(type(n) is int for n in numbers) or not all(isinstance(c.get("text", ""), str) for c in changes):
        raise ScriptError("Block ids in the plan must be whole numbers, and texts must be strings.")
    if any("text" in c and not c["text"].strip() for c in changes):
        raise ScriptError('The plan has an empty text. Use "remove" to remove a paragraph.')
    return plan


def section_ids(plan, resume, profile):
    """Return the ids of the old skills paragraphs, after checking that they hold only skills."""
    section = plan["section"]
    ids = [] if "after" in section else list(range(section["first"], section["last"] + 1))
    known = ids or [section.get("after", 0)]
    if not known or any(i not in resume.text for i in known):
        raise ScriptError("The section in the plan does not exist in this resume.")
    where = {b["id"]: b["where"] for b in resume.blocks}
    if any(not where[i].startswith("body") for i in known):
        raise ScriptError("The skills section is in a header or footer. This cannot be edited safely.")
    jobs = {tidy(line) for job in profile["work_experience"] for line in job["role_description"]["value"].splitlines()}
    contact = [tidy(profile["personal"][k]["value"]) for k in ("email_address", "phone_number")]
    for i in ids:
        text = tidy(resume.text[i])
        if text in jobs or any(c and c in text for c in contact):
            raise ScriptError(f"Block {i} is part of the work experience or contact details, not the skills section.")
    return ids


# --- Editing ---

def check_editable(paragraph):
    for element in paragraph.iter():
        if element.tag in TRACKED:
            raise ScriptError("The skills section has tracked changes. Accept or reject them in Word, then start again.")
    for child in paragraph:
        if child.tag == R:
            unknown = [c for c in child if c.tag not in CHARACTERS and c.tag not in (T, RPR) and c.tag not in IGNORED]
        else:
            unknown = [] if child.tag == PPR or child.tag in IGNORED or not isinstance(child.tag, str) else [child]
        if unknown:
            kind = etree.QName(unknown[0]).localname
            raise ScriptError(
                f"A line in the skills section holds something other than plain text ({kind}, for example a "
                "link, picture, symbol or form field). It cannot be edited safely."
            )


def read_characters(paragraph):
    """Return [(character, run)] for a paragraph."""
    result = []
    for run in paragraph.iterchildren(R):
        for child in run:
            text = child.text or "" if child.tag == T else CHARACTERS.get(child.tag, "")
            result += [(character, run) for character in text]
    return result


def choose_runs(old, new_text):
    """Decide which old run each new character takes its formatting from.

    A category label keeps the label's formatting and each skill keeps its own, even
    when it moves. New skills and separators take the section's most common formatting.
    """
    old_text = "".join(c for c, _ in old)
    old_label, new_label = LABEL.match(old_text), LABEL.match(new_text)
    label_end = old_label.end() if old_label else 0
    rest = old[label_end:] or old
    common = Counter(key(run.find(RPR)) for c, run in rest if not c.isspace()).most_common(1)
    usual = next((run for c, run in rest if common and key(run.find(RPR)) == common[0][0]), old[0][1])

    runs, position = [], 0
    if new_label:
        position = new_label.end()
        if old_label and old_label.group() == new_label.group():
            runs = [run for _, run in old[:label_end]]
        elif old_label:
            name = len(new_label.group().rstrip())
            runs = [old[0][1]] * name + [usual] * (position - name)
        else:
            runs = [usual] * position
    for number, piece in enumerate(SEPARATORS.split(new_text[position:])):
        core = piece.strip()
        found = re.search(term_pattern(core), old_text[label_end:]) if core and number % 2 == 0 else None
        if found and len(found.group()) == len(core):
            lead = len(piece) - len(piece.lstrip())
            start = label_end + found.start()
            runs += [usual] * lead + [run for _, run in old[start:start + len(core)]]
            runs += [usual] * (len(piece) - lead - len(core))
        else:
            runs += [usual] * len(piece)
    return runs


def set_text(paragraph, new_text):
    check_editable(paragraph)
    old = read_characters(paragraph)
    if not old:
        raise ScriptError("A paragraph in the plan has no text to take the formatting from.")
    runs = choose_runs(old, new_text)
    first = next(paragraph.iterchildren(R))
    place = paragraph.index(first)
    for run in list(paragraph.iterchildren(R)):
        paragraph.remove(run)
    for error in list(paragraph.iterchildren(qn("w:proofErr"))):
        place -= paragraph.index(error) < place
        paragraph.remove(error)

    codes = {"\t": qn("w:tab"), "\n": qn("w:br")}
    new_run = model = None
    for character, run in zip(new_text, runs):
        if run is not model:
            model, new_run = run, etree.Element(R, run.attrib, nsmap=run.nsmap)
            if run.find(RPR) is not None:
                new_run.append(copy.deepcopy(run.find(RPR)))
            paragraph.insert(place, new_run)
            place += 1
        if character in codes:
            etree.SubElement(new_run, codes[character])
            continue
        last = new_run[-1] if len(new_run) else None
        if last is None or last.tag != T:
            last = etree.SubElement(new_run, T)
            last.text = ""
            last.set(XML_SPACE, "preserve")
        last.text += character


def copy_paragraph(model):
    """An empty twin of a paragraph: same style, numbering and runs, but no identity of its own."""
    new = copy.deepcopy(model)
    new.tail = None
    for name in list(new.attrib):
        if etree.QName(name).localname in ("paraId", "textId"):
            del new.attrib[name]
    for child in list(new):
        if child.tag in IGNORED:
            new.remove(child)
    properties = new.find(PPR)
    if properties is not None and properties.find(SECT) is not None:
        properties.remove(properties.find(SECT))
    return new


def remove_paragraph(paragraph):
    parent = paragraph.getparent()
    if paragraph.find(f"{PPR}/{SECT}") is not None or sum(child.tag == P for child in parent) < 2:
        raise ScriptError("A line to be removed holds a table cell or page section together, so it cannot be removed safely.")
    parent.remove(paragraph)


def apply_changes(resume, plan, ids):
    """Change the XML. Return the new lines of the section, in order."""
    lines = {i: [resume.text[i]] for i in ids}
    allowed_after = ids or [plan["section"]["after"]]
    pairs = {i: [resume.elements[i], *twins(resume.elements[i])] for i in allowed_after}
    models = {}
    for change in plan["changes"]:  # Models come from the untouched resume.
        if "after" in change:
            like = change.get("like", change["after"])
            if like not in resume.text or (ids and like not in ids):
                raise ScriptError('"like" must be a block in the skills section.')
            found = [resume.elements[like], *twins(resume.elements[like])]
            for element in found:
                check_editable(element)
            models[like] = [copy_paragraph(element) for element in found]

    used, last_after, extra = set(), {}, {i: [] for i in allowed_after}
    for change in plan["changes"]:
        target = change.get("block", change.get("remove", change.get("after")))
        if target not in allowed_after or ("after" not in change and target not in ids):
            raise ScriptError(f"Block {target} is outside the skills section, so it was not changed.")
        if "after" in change:
            model = models[change.get("like", target)]
            new = []
            for place, element in enumerate(pairs[target]):
                paragraph = copy.deepcopy(model[min(place, len(model) - 1)])
                set_text(paragraph, change["text"])
                anchor = last_after.get(target, pairs[target])[place]
                anchor.addnext(paragraph)
                new.append(paragraph)
            last_after[target] = new
            extra[target].append(change["text"])
            continue
        if target in used:
            raise ScriptError(f"The plan changes block {target} twice.")
        used.add(target)
        if "block" in change:
            if change["text"] != resume.text[target]:
                for element in pairs[target]:
                    set_text(element, change["text"])
            lines[target] = [change["text"]]
    for change in plan["changes"]:  # Last, so that "after" can point at a removed line.
        if "remove" in change:
            for element in pairs[change["remove"]]:
                remove_paragraph(element)
            lines[change["remove"]] = []
    return [line for i in allowed_after for line in lines.get(i, []) + extra[i]]


def load_job(args):
    return (read_json(args.profile, "profile"), read_json(args.match, "match file"),
            read_json(args.jd, "job description file"))


def build(base, plan, profile, match, jd):
    """Return (new file bytes, before lines, after lines, summary, errors)."""
    digest = sha256(base)
    if {plan.get("source_sha256"), profile["source_sha256"], match["source_sha256"]} != {digest}:
        raise ScriptError("The resume, profile, match file and plan do not belong together. Start again from extract-resume.")
    undecided = [e["wording"] for e in match["keywords"] if e["decision"] == "undecided"]
    if undecided:
        raise ScriptError(f"{len(undecided)} keyword(s) are still undecided. Finish match-skills first.")
    resume = Resume(base)
    ids = section_ids(plan, resume, profile)
    before = [resume.text[i] for i in ids]
    after = apply_changes(resume, plan, ids)
    if not after:
        raise ScriptError("The plan would leave the skills section empty.")
    # In a new section the first line may be its heading.
    heading = 0 if ids or len(after) < 2 or SEPARATORS.search(after[0]) else 1
    errors, summary = compare_skills(before, after[heading:], plan, profile, match, jd)
    return resume.save(), before, after, summary, errors


def main():
    parser = argparse.ArgumentParser(description="Tailor the skills section in a copy of a resume.")
    parser.add_argument("base", type=Path)
    parser.add_argument("plan", type=Path)
    for name in ("profile", "match", "jd"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--preview", action="store_true", help="show the change; write nothing")
    mode.add_argument("--out", type=Path, help="write the tailored resume here")
    parser.add_argument("--replace", action="store_true", help="replace an existing output file")
    args = parser.parse_args()

    base, plan = read_bytes(args.base, "base resume"), read_plan(args.plan)
    data, before, after, summary, errors = build(base, plan, *load_job(args))
    result = {"ok": not errors, "before": before, "after": after, **summary}
    if errors:
        return {**result, "error": f"The plan has {len(errors)} problem(s). Nothing was written.", "errors": errors}
    if args.out:
        if args.out.suffix.lower() != ".docx":
            raise ScriptError("The output file must end in .docx.")
        if args.out.exists():
            if args.out.samefile(args.base):
                raise ScriptError("The output must not be the base resume.")
            if not args.replace:
                raise ScriptError(
                    "The output file already exists. Ask the user whether to replace it (--replace) or use another name."
                )
        write_bytes(args.out, data, "tailored resume")
        if read_bytes(args.base, "base resume") != base:
            raise ScriptError("The base resume changed while this was running. Check it before going on.")
        result["saved"] = args.out.as_posix()
    return result


if __name__ == "__main__":
    run_main(main)
