"""Check a tailored resume against the base resume. Changes nothing.

    verify_docx.py BASE.docx NEW.docx PLAN.json --profile P.json --match M.json --jd J.json [--pages]

Reads both files afresh instead of trusting edit_skills.py. --pages also makes
temporary PDFs to compare the number of pages. Exit code 1 means a check failed.
"""

import argparse
import io
import re
import zipfile
from pathlib import Path

from lxml import etree

from _common import ScriptError, read_bytes, read_json, run_main, sha256, term_pattern, tidy
from edit_skills import (PPR, R, RPR, SECT, SEPARATORS, Resume, check_editable, compare_skills, copy_paragraph, key,
                         load_job, read_plan, section_ids, split_line, twins)
from export_pdf import count_pages, make_pdf
from match_skills import shows


def new_section_ids(plan, base, new, old_ids):
    """The tailored section starts at the same place and takes up any difference in length."""
    start = old_ids[0] if old_ids else plan["section"]["after"] + 1
    return list(range(start, start + len(old_ids) + len(new.blocks) - len(base.blocks)))


def without_section(resume, ids):
    """The document's XML with the skills paragraphs taken out."""
    paragraphs = [element for i in ids for element in (resume.elements[i], *twins(resume.elements[i]))]
    for element in paragraphs:
        element.getparent().remove(element)
    return etree.tostring(resume.root, method="c14n")


def other_parts(data, skip):
    with zipfile.ZipFile(io.BytesIO(data)) as package:
        return [(item.filename, None if item.filename == skip else package.read(item.filename))
                for item in package.infolist()]


def formats(paragraphs):
    """The paragraph and run formatting used by some paragraphs."""
    looks = set()
    for paragraph in paragraphs:
        paragraph = copy_paragraph(paragraph)
        looks.add(("paragraph", key(paragraph.find(PPR))))
        looks |= {("run", key(run.find(RPR))) for run in paragraph.iter(R)}
    return looks


def is_plain(paragraph):
    try:
        check_editable(paragraph)
    except ScriptError:
        return False
    return True


def coverage(jd, before, after):
    result = {}
    for group in ("required", "preferred"):
        words = [k["wording"] for k in jd["keywords"] if k["requirement"] == group]

        def found(resume):
            return [w for w in words if any(re.search(term_pattern(w), tidy(t)) for t in resume.text.values())]

        result[group] = {"total": len(words), "before": len(found(before)), "after": len(found(after)),
                         "gaps": [w for w in words if w not in found(after)]}
    return result


def main():
    parser = argparse.ArgumentParser(description="Check a tailored resume.")
    parser.add_argument("base", type=Path)
    parser.add_argument("new", type=Path)
    parser.add_argument("plan", type=Path)
    for name in ("profile", "match", "jd"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    parser.add_argument("--pages", action="store_true", help="compare page counts, using Word or LibreOffice")
    args = parser.parse_args()

    checks = []

    def check(name, passed, detail=""):
        checks.append({"check": name, "result": {True: "pass", False: "FAIL", None: "not checked"}[passed],
                       **({"detail": detail} if detail else {})})
        return passed

    base_data, plan = read_bytes(args.base, "base resume"), read_plan(args.plan)
    profile, match, jd = load_job(args)
    same = sha256(base_data) == profile["source_sha256"] == plan.get("source_sha256") == match["source_sha256"]
    if not check("The base resume is unchanged", same):
        return {"ok": False, "error": "The base resume is not the one the profile was made from.", "checks": checks}
    base = Resume(base_data)
    old_ids = section_ids(plan, base, profile)

    new_data = read_bytes(args.new, "tailored resume")
    try:
        new = Resume(new_data)
        ids = new_section_ids(plan, base, new, old_ids)
        if not ids or ids[-1] > len(new.blocks):
            raise ScriptError("The skills section was not found where it should be.")
    except ScriptError as error:
        check("The new file opens and has its skills section", False, str(error))
        return {"ok": False, "error": "The tailored resume could not be read.", "checks": checks}
    check("The new file opens and has its skills section", True)

    before, after = [base.text[i] for i in old_ids], [new.text[i] for i in ids]
    wanted = [base.elements[i] for i in old_ids]
    if not old_ids:
        wanted = [base.elements[c.get("like", c["after"])] for c in plan["changes"]]
    known, used = formats(wanted), formats([new.elements[i] for i in ids])
    untouched = {key(e) for e in wanted}
    plain = all(key(new.elements[i]) in untouched or is_plain(new.elements[i]) for i in ids)
    check("Fonts and styles in the skills section match the original", plain and used <= known)

    heading = 0 if old_ids or len(after) < 2 or SEPARATORS.search(after[0]) else 1
    skill_lines = after[heading:]
    errors, summary = compare_skills(before, skill_lines, plan, profile, match, jd)
    check("Every skill comes from the resume or the user", not errors, "; ".join(errors))

    order_same = [t for i, t in base.text.items() if i not in old_ids] == [t for i, t in new.text.items() if i not in ids]
    check("The text reads in the same order as before", order_same)
    covered = coverage(jd, base, new)

    # Last, because this takes the documents apart.
    parts_same = other_parts(base_data, base.part) == other_parts(new_data, new.part)
    body_same = without_section(base, old_ids) == without_section(new, ids)
    check("Everything outside the skills section is identical", parts_same and body_same,
          "" if parts_same and body_same else "Different: " + " and ".join(
              n for n, ok in (("the main text", body_same), ("other parts of the file", parts_same)) if not ok))

    if args.pages:
        pages = []
        for data in (base_data, new_data):
            pdf, program = make_pdf(data)
            pages.append(count_pages(pdf) if pdf else None)
        if None in pages:
            check("The page count has not grown", None, "No PDF program could be used.")
        else:
            check("The page count has not grown", pages[1] <= pages[0], f"{pages[0]} before, {pages[1]} now ({program})")
    else:
        check("The page count has not grown", None, "Run with --pages to check.")

    jobs = [tidy(job[k]["value"]) for job in profile["work_experience"] for k in ("job_title", "role_description")]
    names = [name for line in skill_lines for name in split_line(line)[1]]
    variants = {w.casefold(): [k["wording"], *k["variants"]] for k in jd["keywords"] for w in (k["wording"], *k["variants"])}
    unsupported = [n for n in names if not any(shows(t, n, *variants.get(n.casefold(), [])) for t in jobs)]
    notes = []
    places = {b["where"] for b in new.blocks}
    if any("text box" in p for p in places) or any(p.startswith(("header", "footer")) for p in places):
        notes.append("Some text is in a header, footer or text box. Some application systems skip those.")
    if any("table" in p for p in places):
        notes.append("Some text is in a table. Some application systems read tables in a different order.")

    failed = [c["check"] for c in checks if c["result"] == "FAIL"]
    result = {"ok": not failed, "checks": checks, "changes": summary, "coverage": covered,
              "skills_not_shown_in_any_job": unsupported, "notes": notes}
    if failed:
        result["error"] = f"{len(failed)} check(s) failed. Do not use this file."
    return result


if __name__ == "__main__":
    run_main(main)
