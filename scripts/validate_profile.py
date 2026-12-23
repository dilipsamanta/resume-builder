"""Check profile.json, and optionally write a readable profile.md.

    validate_profile.py profile.json [--text FILE.json] [--markdown profile.md]
                                     [--base RESUME.docx ...]

--text      the output of extract_docx.py. Every value marked "source": "resume"
            must really appear there, and role descriptions must match word for word.
--base      report whether each resume file still matches the profile's hash.

Messages name fields, never their contents. Exit code 1 means the profile has errors.
"unresolved" and "date_questions" are not errors: they are things to ask the user.
"""

import argparse
import re
from datetime import date
from pathlib import Path

from _common import ScriptError, read_bytes, read_json, run_main, sha256, tidy, write_bytes

SCHEMA = Path(__file__).resolve().parents[1] / "schemas" / "profile.schema.json"
JOB_FIELDS = ["job_title", "company", "location", "currently_working", "from", "to", "role_description"]
NEVER_SKIPPED = {"given_names", "job_title", "company", "from", "currently_working"}
GAP_MONTHS = 3  # Ask about gaps of at least this many whole months.
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int}


# --- Structure: the few JSON Schema keywords that the schemas in schemas/ use ---

def check_schema(rule, value, where, root, errors):
    if "$ref" in rule:
        rule = root["$defs"][rule["$ref"].rsplit("/", 1)[1]]
    expected = rule.get("type")
    if expected and not isinstance(value, TYPES[expected]):
        errors.append(f"{where}: must be of type {expected}")
        return
    if "minimum" in rule and value < rule["minimum"]:
        errors.append(f"{where}: must be at least {rule['minimum']}")
    if "const" in rule and value != rule["const"]:
        errors.append(f"{where}: must be {rule['const']}")
    if "enum" in rule and value not in rule["enum"]:
        errors.append(f"{where}: must be one of {', '.join(rule['enum'])}")
    if isinstance(value, str):
        if len(value) < rule.get("minLength", 0):
            errors.append(f"{where}: must not be empty")
        elif "pattern" in rule and not re.search(rule["pattern"], value):
            errors.append(f"{where}: is not in the expected format")
    elif isinstance(value, dict):
        known = rule.get("properties", {})
        errors.extend(f"{where}.{key}: is missing" for key in rule.get("required", []) if key not in value)
        if rule.get("additionalProperties") is False and set(value) - set(known):
            # The name of an unknown field could itself be personal, so it is not repeated.
            errors.append(f"{where}: has {len(set(value) - set(known))} field(s) that do not belong there")
        for key in known:
            if key in value:
                check_schema(known[key], value[key], f"{where}.{key}", root, errors)
    elif isinstance(value, list) and "items" in rule:
        for number, item in enumerate(value):
            check_schema(rule["items"], item, f"{where}[{number}]", root, errors)


# --- Meaning ---

def all_fields(profile):
    for key, field in profile["personal"].items():
        yield f"personal.{key}", key, field, None
    for number, job in enumerate(profile["work_experience"]):
        for key in JOB_FIELDS:
            yield f"work_experience[{number}].{key}", key, job[key], job


def check_meaning(profile):
    errors, unresolved = [], []
    for where, key, field, job in all_fields(profile):
        value, status = field["value"], field["status"]
        ends_now = key == "to" and job["currently_working"]["value"]
        if ends_now and value:
            errors.append(f"{where}: must be empty while Currently Working is Yes")
        if status == "unconfirmed":
            unresolved.append(where)
        elif status == "not_applicable":
            if key in NEVER_SKIPPED:
                errors.append(f"{where}: is required, so it cannot be not_applicable")
            elif value:
                errors.append(f"{where}: must be empty when not_applicable")
        elif value == "" and not ends_now:
            errors.append(f"{where}: is empty, so it cannot be confirmed")
        elif key in ("from", "to") and len(value) == 4:
            errors.append(f"{where}: needs a month before it can be confirmed")
    for number, job in enumerate(profile["work_experience"]):
        start, end = job["from"]["value"], job["to"]["value"]
        if len(start) == len(end) == 7 and start > end:
            errors.append(f"work_experience[{number}]: ends before it starts")
    for number, skill in enumerate(profile["skills"]):
        if skill["source"] == "user" and not skill["evidence"].strip():
            errors.append(f"skills[{number}]: a skill from the user needs their answer as evidence")
    return errors, unresolved


def months(text):
    return int(text[:4]) * 12 + int(text[5:]) - 1


def date_questions(profile, today):
    """Overlaps, gaps, future dates and order. These are questions for the user, not errors."""
    questions, jobs = [], []
    for number, job in enumerate(profile["work_experience"]):
        start, end = job["from"]["value"], job["to"]["value"]
        current = job["currently_working"]["value"]
        if len(start) != 7 or not (current or len(end) == 7):
            continue
        now = today.year * 12 + today.month - 1
        first, last = months(start), max(now, months(start)) if current else months(end)
        if first > now or last > now:
            questions.append({"kind": "future_date", "jobs": [number]})
        jobs.append((first, last, number))
    for i, (first, last, number) in enumerate(jobs):
        for other_first, other_last, other in jobs[i + 1:]:
            # Ending and starting in the same month is an ordinary job change.
            if first < other_last and other_first < last:
                questions.append({"kind": "overlap", "jobs": [number, other]})
    covered = None
    for first, last, number in sorted(jobs):
        if covered and first - covered[0] - 1 >= GAP_MONTHS:
            questions.append({"kind": "gap", "jobs": [covered[1], number], "months": first - covered[0] - 1})
        if covered is None or last > covered[0]:
            covered = (last, number)
    if [j[2] for j in sorted(jobs, key=lambda j: (-j[1], -j[0]))] != [j[2] for j in jobs]:
        questions.append({"kind": "not_newest_first", "jobs": [j[2] for j in jobs]})
    return questions


# --- Tracing values back to the resume ---

class ResumeText:
    def __init__(self, extracted):
        try:
            self.blocks = [(block["id"], tidy(block["text"])) for block in extracted["blocks"]]
            links = [tidy(link["url"]) for block in extracted["blocks"] for link in block.get("links", [])]
        except (KeyError, TypeError):
            raise ScriptError("The extracted text file is not in the expected shape. Run extract_docx.py again.") from None
        self.searchable = [text.casefold() for _, text in self.blocks] + [link.casefold() for link in links]

    def has(self, value):
        """The value appears as whole words, ignoring case and spacing."""
        value = tidy(value).casefold()
        before = r"(?<!\w)" if value[:1].isascii() and value[:1].isalnum() else ""
        after = r"(?![\w+#])" if value[-1:].isascii() and value[-1:].isalnum() else ""
        pattern = re.compile(before + re.escape(value) + after)
        return any(pattern.search(text) for text in self.searchable)

    def has_digits(self, value):
        digits = re.sub(r"\D", "", value)
        return bool(digits) and any(digits in re.sub(r"\D", "", text) for text in self.searchable)

    def has_country_code(self, value):
        """The code is written with + or 00, so a stray digit does not count."""
        digits = re.sub(r"\D", "", value)
        pattern = re.compile(r"(\+|(?<!\d)00)[\s(]*" + digits)
        return bool(digits) and any(pattern.search(text) for text in self.searchable)

    def has_year(self, year):
        pattern = re.compile(rf"(?<!\d)({year}|{year[2:]})(?!\d)")
        return any(pattern.search(text) for text in self.searchable)

    def find_lines(self, description):
        """Return the block ids of the description's lines, with None for a line that is not there."""
        found, position = [], 0
        for line in filter(None, map(tidy, description.splitlines())):
            order = list(range(position, len(self.blocks))) + list(range(position))
            match = next((i for i in order if line in self.blocks[i][1]), None)
            found.append(None if match is None else self.blocks[match][0])
            position = position if match is None else match
        return found


def check_sources(profile, text):
    """Return (errors, notes) for values that claim to come from the resume."""
    errors, skipped = [], []
    for where, key, field, _ in all_fields(profile):
        value = field["value"]
        if field["source"] != "resume" or key == "currently_working" or not value:
            continue
        if key == "role_description":
            ids = text.find_lines(value)
            if None in ids:
                errors.append(f"{where}: line {ids.index(None) + 1} is not word for word in the resume")
            else:
                missed = sorted(set(range(min(ids), max(ids))) - set(ids))
                if missed:
                    skipped.append({"field": where, "blocks": missed})
            continue
        if key in ("from", "to"):
            found = text.has_year(value[:4])
        elif key == "phone_number":
            found = text.has_digits(value)
        elif key == "country_phone_code":
            found = text.has_country_code(value)
        else:
            found = text.has(value)
        if not found:
            errors.append(f"{where}: is marked as from the resume but is not there")
    for number, skill in enumerate(profile["skills"]):
        if skill["source"] == "resume" and not text.has(skill["name"]):
            errors.append(f"skills[{number}]: is marked as from the resume but is not there")
    return errors, skipped


# --- Readable version ---

def label(key):
    special = {"given_names": "Given Name(s)", "local_given_names": "Local Given Name(s)"}
    return special.get(key, key.replace("_", " ").title())


def shown(field):
    if field["status"] == "not_applicable":
        return "Not applicable"
    value = field["value"]
    value = {True: "Yes", False: "No"}[value] if isinstance(value, bool) else value
    if field["status"] == "unconfirmed":
        return f"{value} (to confirm)" if value else "(to ask)"
    return value


def cell(text):
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def to_markdown(profile):
    lines = ["# Resume profile", "", f"Source: `{profile['source_file']}`", "", "## Personal details", "",
             "| Field | Value | From |", "|---|---|---|"]
    for key, field in profile["personal"].items():
        origin = field["source"] if field["value"] else ""
        lines.append(f"| {label(key)} | {cell(shown(field))} | {origin} |")
    lines += ["", "## Work experience"]
    for job in profile["work_experience"]:
        lines += ["", f"### {shown(job['job_title'])}, {shown(job['company'])}", ""]
        for key in ("location", "currently_working", "from", "to"):
            ends_now = key == "to" and job["currently_working"]["value"]
            lines.append(f"- {label(key)}: {'Present' if ends_now else shown(job[key])}")
        # Two trailing spaces keep the resume's own line breaks.
        lines += ["", shown(job["role_description"]).replace("\n", "  \n")]
    lines += ["", "## Skills", ""]
    groups = {}
    for skill in profile["skills"]:
        groups.setdefault(skill["category"], []).append(
            skill["name"] + (" (added by user)" if skill["source"] == "user" else ""))
    lines += [f"- **{name}:** {', '.join(items)}" if name else f"- {', '.join(items)}" for name, items in groups.items()]
    if not groups:
        lines.append("None listed.")
    return "\n".join(lines) + "\n"


def base_status(path, expected):
    if not path.exists():
        return "missing"
    return "same" if sha256(read_bytes(path, "resume")) == expected else "changed"


def main():
    parser = argparse.ArgumentParser(description="Check a build-resume profile.")
    parser.add_argument("profile", type=Path)
    parser.add_argument("--text", type=Path, help="output file of extract_docx.py")
    parser.add_argument("--markdown", type=Path, help="write a readable version here")
    parser.add_argument("--base", type=Path, action="append", default=[], help="resume file to compare with the hash")
    args = parser.parse_args()

    profile, schema = read_json(args.profile, "profile"), read_json(SCHEMA, "profile schema")
    errors = []
    check_schema(schema, profile, "profile", schema, errors)
    errors = [error.replace("profile.", "", 1) for error in errors]
    if errors:
        return {"ok": False, "error": f"The profile has {len(errors)} problem(s) in its structure.", "errors": errors}

    errors, unresolved = check_meaning(profile)
    skipped = []
    if args.text:
        extracted = read_json(args.text, "extracted text")
        if extracted.get("sha256") != profile["source_sha256"]:
            raise ScriptError("The extracted text belongs to a different version of the resume. Run extract_docx.py again.")
        source_errors, skipped = check_sources(profile, ResumeText(extracted))
        errors += source_errors
    if errors:
        return {"ok": False, "error": f"The profile has {len(errors)} problem(s).", "errors": errors}

    if args.markdown:
        write_bytes(args.markdown, to_markdown(profile).encode("utf-8"), "readable profile")
    return {
        "ok": True,
        "complete": not unresolved,
        "unresolved": unresolved,
        "date_questions": date_questions(profile, date.today()),
        "skipped_lines": skipped,
        "traced_to_resume": bool(args.text),
        "base_files": [{"file": path.as_posix(), "status": base_status(path, profile["source_sha256"])} for path in args.base],
    }


if __name__ == "__main__":
    run_main(main)
