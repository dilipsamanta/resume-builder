"""Check a job description file against the text it came from, and save it.

    validate_jd.py DRAFT.json --text JD.txt                  check only
    validate_jd.py DRAFT.json --text JD.txt --save jd        check, then save
                   [--with-title] [--replace]

Counts how often each keyword appears, so Claude does not have to. --save needs
"confirmed_by_user": true and writes jd/<company>.json, plus the JD's text as
jd/<company>.txt, because postings are often taken down.
"""

import argparse
import json
import re
from pathlib import Path

from _common import ScriptError, file_slug, read_bytes, read_json, run_main, term_pattern, tidy, write_bytes
from validate_profile import check_schema

SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "jd.schema.json"

# Wording aimed at an AI rather than a person. This is only a safety net for text
# that Claude did not report; it does not catch everything.
AIMED_AT_AI = re.compile(
    r"(ignore|disregard|forget|override)\b.{0,40}\b(instruction|prompt|rule|direction)s?"
    r"|\b(system prompt|language model|llm)\b.{0,60}\b(must|should|output|respond|add|include|say)\b"
    r"|\b(if|when) you are an? (ai|llm|language model|assistant|bot)\b"
    r"|\b(dear|attention|note to)\s+(ai|llm|assistant|claude|chatgpt)\b",
    re.IGNORECASE,
)


def all_wordings(keyword):
    return [keyword["wording"], *keyword["variants"]]


def count(keyword, text):
    # Longest first, so that "Amazon Web Services (AWS)" is not counted as two.
    patterns = sorted({term_pattern(w) for w in all_wordings(keyword)}, key=len, reverse=True)
    return len(re.findall("|".join(patterns), text))


def check(jd, text):
    """Fill in the counts. Return (errors, not_in_text, unreported)."""
    errors, not_in_text, seen = [], [], {}
    for number, keyword in enumerate(jd["keywords"]):
        for wording in {tidy(w).casefold() for w in all_wordings(keyword)}:
            if wording in seen:
                errors.append(f"keywords[{number}]: shares a wording with keywords[{seen[wording]}]; merge them")
                break
            seen[wording] = number
        keyword["count"] = count(keyword, tidy(text))
        if not re.search(term_pattern(keyword["wording"]), tidy(text)):
            not_in_text.append(keyword["wording"])
    reported = tidy(" ".join(jd["ignored_instructions"])).casefold()
    unreported = [
        number for number, line in enumerate(text.splitlines(), 1)
        if (match := AIMED_AT_AI.search(tidy(line))) and match.group().casefold() not in reported
    ]
    return errors, not_in_text, unreported


def save(jd, text, folder, with_title, replace):
    if not jd["confirmed_by_user"]:
        raise ScriptError("The user has not confirmed this job description yet, so it was not saved.")
    slug = file_slug(jd["company"])
    if not slug:
        raise ScriptError("The company name has no letters or digits to use in a file name. Ask the user for a short name.")
    if with_title:
        slug += "-" + file_slug(jd["job_title"])
    target = folder / f"{slug}.json"
    if target.exists() and not replace:
        raise ScriptError(
            f"{target.name} already exists. Ask the user whether to replace it (--replace) "
            "or to add the job title to the name (--with-title)."
        )
    write_bytes(target.with_suffix(".txt"), text.encode("utf-8"), "job description text")
    write_bytes(target, (json.dumps(jd, ensure_ascii=False, indent=2) + "\n").encode("utf-8"), "job description file")
    return slug, target


def main():
    parser = argparse.ArgumentParser(description="Check and save a job description.")
    parser.add_argument("jd", type=Path)
    parser.add_argument("--text", type=Path, required=True, help="the full text of the job description")
    parser.add_argument("--save", type=Path, metavar="DIR", help="save the confirmed result in this folder")
    parser.add_argument("--with-title", action="store_true", help="add the job title to the file name")
    parser.add_argument("--replace", action="store_true", help="replace a file of the same name")
    args = parser.parse_args()

    jd, schema = read_json(args.jd, "job description file"), read_json(SCHEMA, "job description schema")
    text = read_bytes(args.text, "job description text").decode("utf-8-sig", "replace")
    errors = []
    check_schema(schema, jd, "jd", schema, errors)
    if not errors:
        errors, not_in_text, unreported = check(jd, text)
    if errors:
        return {"ok": False, "error": f"The job description file has {len(errors)} problem(s).", "errors": errors}
    if not jd["keywords"]:
        raise ScriptError("No keywords were listed. Check that the whole job description was read.")

    result = {
        "ok": True,
        "required": sum(k["requirement"] == "required" for k in jd["keywords"]),
        "preferred": sum(k["requirement"] == "preferred" for k in jd["keywords"]),
        "counts": {k["wording"]: k["count"] for k in jd["keywords"]},
        "not_in_text": not_in_text,
        "unreported_ai_text_lines": unreported,
    }
    if args.save:
        result["name"], target = save(jd, text, args.save, args.with_title, args.replace)
        result["saved"] = target.as_posix()
    return result


if __name__ == "__main__":
    run_main(main)
