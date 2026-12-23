"""Compare a job's keywords with the whole resume.

    match_skills.py jd/acme.json profile.json --text TEXT.json --out MATCH.json     first draft
    match_skills.py jd/acme.json profile.json --text TEXT.json --check MATCH.json   check after editing

TEXT.json is the output of extract_docx.py. The draft finds exact wordings and the
variants listed in the JD file; Claude then corrects it and records the user's decisions.

Each keyword in MATCH.json has:
    status    present | different_wording | elsewhere | missing
    skill     the resume's own wording, for present and different_wording
    blocks    ids of the resume text that shows the skill, for elsewhere
    decision  keep | reword | add | leave_out | undecided
"""

import argparse
import json
import re
from pathlib import Path

from _common import ScriptError, read_json, run_main, term_pattern, tidy, write_bytes
from validate_jd import SCHEMA as JD_SCHEMA
from validate_jd import all_wordings
from validate_profile import SCHEMA as PROFILE_SCHEMA
from validate_profile import check_schema

DECISIONS = {
    "present": {"keep"},
    "different_wording": {"reword", "keep"},
    "elsewhere": {"add", "leave_out"},
    "missing": {"add", "leave_out"},
}
KEYS = {"wording", "requirement", "status", "skill", "blocks", "decision"}


def shows(text, *wordings):
    return any(re.search(term_pattern(wording), text) for wording in wordings)


class Resume:
    def __init__(self, profile, extracted):
        if extracted.get("sha256") != profile["source_sha256"]:
            raise ScriptError("The extracted text belongs to a different version of the resume. Run extract_docx.py again.")
        self.listed = [tidy(s["name"]) for s in profile["skills"] if s["source"] == "resume"]
        self.from_user = [tidy(s["name"]) for s in profile["skills"] if s["source"] == "user"]
        self.blocks = {block["id"]: tidy(block["text"]) for block in extracted["blocks"]}
        # What the jobs themselves show, as opposed to a list of skills.
        self.jobs = [tidy(job[key]["value"]) for job in profile["work_experience"] for key in ("job_title", "role_description")]

    def in_text(self, *wordings):
        return [number for number, text in self.blocks.items() if shows(text, *wordings)]

    def in_jobs(self, keyword):
        return any(shows(text, *all_wordings(keyword)) for text in self.jobs)


def draft(jd, resume):
    result = []
    for keyword in jd["keywords"]:
        wording, everything = keyword["wording"], all_wordings(keyword)
        entry = {"wording": wording, "requirement": keyword["requirement"], "status": "missing",
                 "skill": "", "blocks": [], "decision": "undecided"}
        exact = next((s for s in resume.listed if shows(s, wording)), None)
        other = next((s for s in resume.listed if shows(s, *everything)), None)
        blocks = resume.in_text(*everything)
        if exact:
            entry.update(status="present", skill=exact, decision="keep")
        elif other:
            entry.update(status="different_wording", skill=other)
        elif blocks:
            entry.update(status="elsewhere", blocks=blocks)
        elif any(shows(s, *everything) for s in resume.from_user):
            entry["decision"] = "add"  # The user confirmed it for an earlier job.
        result.append(entry)
    return result


def check(jd, resume, match):
    """Return the problems in an edited match file."""
    entries = match.get("keywords")
    if not isinstance(entries, list) or not all(isinstance(e, dict) and set(e) == KEYS for e in entries):
        return [f"every keyword needs exactly these keys: {', '.join(sorted(KEYS))}"]
    keywords = {k["wording"]: k for k in jd["keywords"]}
    if sorted(str(e["wording"]) for e in entries) != sorted(keywords):
        return ["the keywords do not match the job description; make a new draft"]

    errors = []
    for entry in entries:
        name, status, decision = entry["wording"], entry["status"], entry["decision"]
        keyword = keywords[name]
        if entry["requirement"] != keyword["requirement"]:
            errors.append(f"{name}: requirement differs from the job description")
        if status not in DECISIONS:
            errors.append(f"{name}: unknown status")
            continue
        if decision != "undecided" and decision not in DECISIONS[status]:
            errors.append(f"{name}: decision must be one of {', '.join(sorted(DECISIONS[status]))} or undecided")
        if status in ("present", "different_wording"):
            if entry["skill"] not in resume.listed:
                errors.append(f"{name}: 'skill' must be a skill from the resume, exactly as the profile has it")
            elif status == "present" and not shows(entry["skill"], name):
                errors.append(f"{name}: is not present in this wording; use different_wording")
        elif entry["skill"]:
            errors.append(f"{name}: 'skill' must be empty for this status")
        if status == "elsewhere":
            if not entry["blocks"] or not isinstance(entry["blocks"], list) or set(entry["blocks"]) - set(resume.blocks):
                errors.append(f"{name}: 'blocks' must list the resume text that shows it")
        elif entry["blocks"]:
            errors.append(f"{name}: 'blocks' must be empty for this status")
        if status == "missing" and decision == "add" and not any(shows(s, *all_wordings(keyword)) for s in resume.from_user):
            errors.append(f"{name}: cannot be added until the user's confirmation is saved in the profile")
    return errors


def report(jd, resume, entries):
    """Coverage counts a keyword when the JD's exact wording is somewhere in the resume."""
    keywords = {k["wording"]: k for k in jd["keywords"]}
    coverage = {}
    for group in ("required", "preferred"):
        chosen = [e for e in entries if e["requirement"] == group]
        before = {e["wording"] for e in chosen if resume.in_text(e["wording"])}
        after = before | {e["wording"] for e in chosen if e["decision"] in ("reword", "add")}
        coverage[group] = {"total": len(chosen), "before": len(before), "after": len(after)}
    in_new_skills = [e for e in entries if e["status"] in ("present", "different_wording") or e["decision"] == "add"]
    return {
        "by_status": {s: [e["wording"] for e in entries if e["status"] == s] for s in DECISIONS},
        "undecided": [e["wording"] for e in entries if e["decision"] == "undecided"],
        "gaps": [e["wording"] for e in entries if e["status"] == "missing" and e["decision"] != "add"],
        "not_shown_in_any_job": [e["wording"] for e in in_new_skills if not resume.in_jobs(keywords[e["wording"]])],
        "coverage": coverage,
    }


def main():
    parser = argparse.ArgumentParser(description="Compare a job's keywords with a resume.")
    parser.add_argument("jd", type=Path)
    parser.add_argument("profile", type=Path)
    parser.add_argument("--text", type=Path, required=True, help="output file of extract_docx.py")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="write a first draft here")
    mode.add_argument("--check", type=Path, help="check this edited match file")
    args = parser.parse_args()

    jd, profile = read_json(args.jd, "job description file"), read_json(args.profile, "profile")
    for data, path, name in ((jd, JD_SCHEMA, "job description file"), (profile, PROFILE_SCHEMA, "profile")):
        schema, errors = read_json(path, "schema"), []
        check_schema(schema, data, name, schema, errors)
        if errors:
            raise ScriptError(f"The {name} is not valid. Check it with its own script first.")
    if not jd["confirmed_by_user"]:
        raise ScriptError("The user has not confirmed this job description yet.")
    resume = Resume(profile, read_json(args.text, "extracted text"))

    if args.out:
        if args.out.exists():
            raise ScriptError("A match file for this job already exists. Check it with --check, or delete it to start again.")
        entries = draft(jd, resume)
        match = {"schema_version": "1.0", "jd_file": args.jd.as_posix(),
                 "source_sha256": profile["source_sha256"], "keywords": entries}
        write_bytes(args.out, (json.dumps(match, ensure_ascii=False, indent=2) + "\n").encode("utf-8"), "match file")
    else:
        match = read_json(args.check, "match file")
        if match.get("source_sha256") != profile["source_sha256"]:
            raise ScriptError("The match file was made for a different version of the resume. Make a new draft.")
        errors = check(jd, resume, match)
        if errors:
            return {"ok": False, "error": f"The match file has {len(errors)} problem(s).", "errors": errors}
        entries = match["keywords"]
    return {"ok": True, "match_file": (args.out or args.check).as_posix(), **report(jd, resume, entries)}


if __name__ == "__main__":
    run_main(main)
