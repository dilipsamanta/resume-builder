"""Run with the plugin's Python:  python -m unittest discover -s tests -v"""

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import validate_profile as vp  # noqa: E402

BASE = b"stand-in for the resume file"
SHA = hashlib.sha256(BASE).hexdigest()
TEXT = {"sha256": SHA, "blocks": [
    {"id": 1, "text": "JORDAN RIVERS"},
    {"id": 2, "text": "+1 (555) 010-0199", "links": [{"text": "mail", "url": "mailto:jordan@example.com"}]},
    {"id": 3, "text": "Senior Engineer, Acme Rockets, Springfield\tMar 2020 - Present"},
    {"id": 4, "text": "Led a team of five."},
    {"id": 5, "text": "Cut costs by 10%."},
    {"id": 6, "text": "Moved to Kubernetes."},
    {"id": 7, "text": "Engineer, Boreal Software\tJun '16 - Feb 2020"},
    {"id": 8, "text": "Built tools."},
    {"id": 9, "text": "Python, C++, Docker"},
]}


def field(value, status="confirmed", source="resume"):
    return {"value": value, "source": source, "status": status}


def make_job(title, company, start, end, description):
    return {
        "job_title": field(title), "company": field(company), "location": field("", "unconfirmed"),
        "currently_working": field(not end), "from": field(start), "to": field(end),
        "role_description": field(description),
    }


def make_profile():
    keys = json.loads((ROOT / "schemas/profile.schema.json").read_text("utf-8"))["properties"]["personal"]["required"]
    personal = {key: field("", "unconfirmed", "user") for key in keys}
    personal.update(given_names=field("Jordan"), family_name=field("Rivers"), prefix=field("", "not_applicable", "user"),
                    email_address=field("jordan@example.com"), phone_number=field("5550100199"),
                    country_phone_code=field("+1"))
    return {
        "schema_version": "1.0", "source_file": "resume/base.docx", "source_sha256": SHA, "personal": personal,
        "work_experience": [
            make_job("Senior Engineer", "Acme Rockets", "2020-03", "",
                     "Led a team of five.\nCut costs by 10%.\nMoved to Kubernetes."),
            make_job("Engineer", "Boreal Software", "2016-06", "2020-02", "Built tools."),
        ],
        "skills": [{"name": "C++", "category": "", "source": "resume", "evidence": ""}],
    }


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = make_profile()
        self.job = self.profile["work_experience"][0]

    def errors(self):
        found = []
        schema = json.loads(vp.SCHEMA.read_text("utf-8"))
        vp.check_schema(schema, self.profile, "profile", schema, found)
        if not found:
            found = vp.check_meaning(self.profile)[0] + vp.check_sources(self.profile, vp.ResumeText(TEXT))[0]
        return found

    def assert_error(self, *parts):
        found = self.errors()
        self.assertEqual(len(found), 1, found)
        for part in parts:
            self.assertIn(part, found[0])

    def test_good_profile(self):
        self.assertEqual(self.errors(), [])

    def test_unknown_details_become_questions(self):
        unresolved = vp.check_meaning(self.profile)[1]
        self.assertIn("personal.city", unresolved)
        self.assertIn("personal.phone_device_type", unresolved)
        self.assertNotIn("personal.prefix", unresolved)  # marked not applicable, so not asked again

    def test_structure(self):
        self.profile["personal"]["gender"] = field("x")
        self.assert_error("do not belong")

    def test_error_does_not_repeat_content(self):
        self.profile["personal"]["city"] = field("Secretville")
        self.assert_error("personal.city")
        self.assertNotIn("Secretville", self.errors()[0])

    def test_invented_values_are_caught(self):
        for change in (
            lambda p: p["personal"].update(prefix=field("Mr")),
            lambda p: p["personal"].update(country_phone_code=field("+5")),
            lambda p: p["work_experience"][0].update(job_title=field("Principal Engineer")),
            lambda p: p["work_experience"][0].update({"from": field("2019-03")}),
            lambda p: p["skills"][0].update(name="Azure"),
            lambda p: p["skills"][0].update(name="C"),  # not the same as C++
            lambda p: p["skills"][0].update(name="Go", source="user"),  # no evidence
        ):
            self.profile = make_profile()
            change(self.profile)
            self.assertEqual(len(self.errors()), 1)

    def test_role_description_is_word_for_word(self):
        self.job["role_description"] = field("Led a team of five.\nReduced costs by 10%.")
        self.assert_error("line 2", "word for word")

    def test_skipped_line_is_reported(self):
        self.job["role_description"] = field("Led a team of five.\nMoved to Kubernetes.")
        self.assertEqual(vp.check_sources(self.profile, vp.ResumeText(TEXT)),
                         ([], [{"field": "work_experience[0].role_description", "blocks": [5]}]))

    def test_year_only_date_must_be_asked(self):
        self.job["from"] = field("2020", "unconfirmed")
        self.assertEqual(self.errors(), [])
        self.assertIn("work_experience[0].from", vp.check_meaning(self.profile)[1])
        self.job["from"] = field("2020")
        self.assert_error("needs a month")

    def test_required_and_empty_fields(self):
        self.profile["personal"]["given_names"] = field("", "not_applicable")
        self.assert_error("given_names", "required")
        self.profile = make_profile()
        self.profile["personal"]["city"] = field("")
        self.assert_error("cannot be confirmed")

    def test_current_job_has_no_end(self):
        self.job["to"] = field("2024-01", source="user")
        self.assert_error("must be empty while")

    def kinds(self, *spans):
        self.profile["work_experience"] = [make_job("A", "B", s, e, "C") for s, e in spans]
        return [q["kind"] for q in vp.date_questions(self.profile, date(2026, 6, 1))]

    def test_date_questions(self):
        self.assertEqual(self.kinds(("2020-03", ""), ("2016-06", "2020-03")), [])
        self.assertEqual(self.kinds(("2020-03", ""), ("2016-06", "2020-05")), ["overlap"])
        self.assertEqual(self.kinds(("2020-03", ""), ("2016-06", "2019-11")), ["gap"])
        self.assertEqual(self.kinds(("2020-03", ""), ("2016-06", "2019-12")), [])
        self.assertEqual(self.kinds(("2016-06", "2020-02"), ("2020-03", "")), ["not_newest_first"])
        self.assertEqual(self.kinds(("2027-03", "")), ["future_date"])

    def test_markdown(self):
        self.profile["personal"]["city"] = field("A|B", source="user")
        text = vp.to_markdown(self.profile)
        self.assertIn("| City | A\\|B | user |", text)
        self.assertIn("| Prefix | Not applicable |", text)
        self.assertIn("| State | (to ask) |", text)
        self.assertIn("- To: Present", text)

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "Zoë 山田"
            folder.mkdir()
            same, changed = folder / "a.docx", folder / "b.docx"
            same.write_bytes(BASE)
            changed.write_bytes(BASE + b"!")

            def run(profile, text=TEXT):
                for name, data in (("p.json", profile), ("t.json", text)):
                    (folder / name).write_text(json.dumps(data, ensure_ascii=False), "utf-8")
                done = subprocess.run(
                    [sys.executable, "-B", str(vp.__file__), folder / "p.json", "--text", folder / "t.json",
                     "--markdown", folder / "p.md", "--base", same, "--base", changed, "--base", folder / "c.docx"],
                    capture_output=True)
                self.assertEqual(done.stderr, b"")
                return done.returncode, json.loads(done.stdout.decode("utf-8"))

            code, result = run(self.profile)
            self.assertEqual((code, result["complete"]), (0, False))
            self.assertEqual([f["status"] for f in result["base_files"]], ["same", "changed", "missing"])
            self.assertTrue((folder / "p.md").exists())

            (folder / "p.md").unlink()
            bad = copy.deepcopy(self.profile)
            bad["skills"][0]["name"] = "Azure"
            code, result = run(bad)
            self.assertEqual((code, len(result["errors"])), (1, 1))
            self.assertFalse((folder / "p.md").exists())

            code, result = run(self.profile, {**TEXT, "sha256": "0" * 64})
            self.assertIn("different version", result["error"])


if __name__ == "__main__":
    unittest.main()
