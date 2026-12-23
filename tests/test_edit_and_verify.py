"""Run with the plugin's Python:  python -m unittest discover -s tests -v"""

import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

import docx
from docx.oxml import OxmlElement

import resumes

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import edit_skills as es  # noqa: E402
import match_skills as ms  # noqa: E402
import verify_docx as vd  # noqa: E402
from _common import ScriptError, sha256  # noqa: E402
from test_validate_jd import keyword, make_jd  # noqa: E402
from test_validate_profile import field, make_job, make_profile  # noqa: E402

JD = make_jd(keywords=[
    keyword("Kubernetes", variants=["K8s"]), keyword("Go"), keyword("Python"), keyword("Azure", "preferred"),
])

# For each layout: old line -> new line. A tuple means a new line after the old one.
CASES = {
    "simple": {"Python, SQL, Docker, C++": "Kubernetes, Go, Python, C++, SQL, Docker"},
    "two_column_table": {"Python, SQL, Docker, C++": "Kubernetes, Go, Python, C++, SQL, Docker"},
    "contact_in_header": {"Python, SQL, Docker, C++": "Go, Python, SQL, Docker, C++, Kubernetes"},
    "contact_in_text_box": {"Python, SQL, Docker, C++": "Go, Python, SQL, Docker, C++, Kubernetes"},
    "several_titles": {"Python, SQL, Docker, C++": "Go, Python, SQL, Docker, C++"},
    "year_only": {"Python, SQL, Docker, C++": "Python, SQL, Docker, C++, Go"},
    "non_english_name": {"Python, SQL, Docker, C++": "Go, Python, SQL, Docker, C++"},
    "bold_labels": {"Languages: Python, C++": "Languages: Go, C++, Python",
                    "Cloud: AWS, Docker": "Cloud: Kubernetes, Docker, AWS"},
    "skills_table": {"Languages": "Languages", "Python, SQL": "Go, Python, SQL",
                     "Tools": "Tools", "Docker, Git": "Kubernetes, Docker, Git"},
    "skills_bullets": {"Python": "Kubernetes", "SQL": "Python", "Docker": ("SQL", "Docker", "Go")},
    "skills_tabs": {"Python\tSQL\tDocker": "Kubernetes\tPython\tSQL", "Git\tLinux\tC++": ("Docker\tGit\tLinux", "C++\tGo")},
    "skills_in_text_box": {"Python, SQL, Docker": "Go, Kubernetes, Python, SQL, Docker"},
    "designed": {"Languages: Python, SQL, C++": "Languages: Go, SQL, Python, C++",
                 "Platforms: Docker, Linux, Git": "Platforms: Kubernetes, Linux, Docker, Git"},
}


class EditAndVerifyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "Zoë 山田 files"
        self.folder.mkdir()

    def load(self, document):
        out = io.BytesIO()
        document.save(out)
        self.base = out.getvalue()
        self.resume = es.Resume(self.base)
        self.ids = {text: i for i, text in self.resume.text.items()}

    def job_files(self, old_lines):
        profile = make_profile()
        profile["source_sha256"] = sha256(self.base)
        profile["work_experience"] = [make_job("Senior Engineer", "Acme Rockets", "2020-03", "", "\n".join(resumes.ACME))]
        profile["personal"]["phone_number"] = field("555 010 0199")
        names = [n for line in old_lines for n in es.split_line(line)[1]]
        profile["skills"] = [{"name": n, "category": "", "source": "resume", "evidence": ""} for n in names]
        profile["skills"].append({"name": "Go", "category": "", "source": "user", "evidence": "Acme, 2021"})
        extracted = {"sha256": sha256(self.base), "blocks": self.resume.blocks}
        entries = ms.draft(JD, ms.Resume(profile, extracted))
        for entry in entries:
            if entry["decision"] == "undecided":
                entry["decision"] = "add" if entry["wording"] == "Kubernetes" else "leave_out"
        return profile, {"source_sha256": sha256(self.base), "keywords": entries}, JD

    def plan(self, section, changes, **more):
        return {"schema_version": "1.0", "source_sha256": sha256(self.base), "section": section, "changes": changes, **more}

    def plan_for(self, case):
        ids = [self.ids[line] for line in case]
        changes = []
        for line, new in case.items():
            first, *extra = new if isinstance(new, tuple) else (new,)
            changes.append({"block": self.ids[line], "text": first})
            changes += [{"after": self.ids[line], "text": text} for text in extra]
        return self.plan({"first": min(ids), "last": max(ids)}, changes)

    def verify(self, new, plan, files, *extra):
        for name, data in (("base.docx", self.base), ("new.docx", new)):
            (self.folder / name).write_bytes(data)
        for name, data in zip(("plan", "profile", "match", "jd"), (plan, *files)):
            (self.folder / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), "utf-8")
        f = lambda name: str(self.folder / name)  # noqa: E731
        with mock.patch.object(sys, "argv", ["verify", f("base.docx"), f("new.docx"), f("plan.json"), "--profile",
                                             f("profile.json"), "--match", f("match.json"), "--jd", f("jd.json"), *extra]):
            return vd.main()

    def failed(self, result):
        return [c["check"] for c in result["checks"] if c["result"] == "FAIL"]

    def tailor(self, name):
        self.load(getattr(resumes, name)())
        case = CASES[name]
        files, plan = self.job_files(case), self.plan_for(case)
        new, before, after, summary, errors = es.build(self.base, plan, *files)
        self.assertEqual(errors, [])
        return new, plan, files, before, after, summary

    def test_every_layout(self):
        for name, case in CASES.items():
            with self.subTest(name):
                new, plan, files, before, after, summary = self.tailor(name)
                expected = [t for value in case.values() for t in (value if isinstance(value, tuple) else (value,))]
                self.assertEqual((before, after), (list(case), expected))
                self.assertIn("Go", summary["added"])
                result = self.verify(new, plan, files)
                self.assertEqual((result["ok"], self.failed(result)), (True, []), result)
                self.assertLess(result["coverage"]["required"]["before"], result["coverage"]["required"]["after"])
                # An independent look at the result: only the skills lines differ.
                old_text, new_text = (list(es.Resume(d).text.values()) for d in (self.base, new))
                self.assertEqual([t for t in old_text if t not in before], [t for t in new_text if t not in after])

    def test_formatting_follows_each_skill(self):
        new = self.tailor("designed")[0]
        line = next(p for p in docx.Document(io.BytesIO(new)).paragraphs if p.text.startswith("Languages"))
        self.assertEqual([(r.text, r.bold) for r in line.runs], [
            ("Languages: ", True), ("Go, SQL, ", None), ("Python", True), (", C++", None)])
        self.assertEqual({r.font.size.pt for r in line.runs}, {10})
        self.assertEqual(str(line.runs[0].font.color.rgb), "1F4E79")

    def test_new_bullet_keeps_its_style(self):
        new = self.tailor("skills_bullets")[0]
        line = next(p for p in docx.Document(io.BytesIO(new)).paragraphs if p.text == "Go")
        self.assertEqual(line.style.name, "List Bullet")

    def test_both_copies_of_a_text_box_change(self):
        new = self.tailor("skills_in_text_box")[0]
        xml = zipfile.ZipFile(io.BytesIO(new)).read("word/document.xml").decode("utf-8")
        self.assertEqual(xml.count("Go, Kubernetes, Python"), 2)

    def test_no_skills_section(self):
        self.load(resumes.no_skills_section())
        files = self.job_files([])
        last, heading = self.ids[resumes.BOREAL[0]], self.ids["Experience"]
        body = next(i for t, i in self.ids.items() if t.startswith("12 Elm"))
        plan = self.plan({"after": last}, [{"after": last, "like": heading, "text": "Skills"},
                                           {"after": last, "like": self.ids["Jordan Rivers"], "text": "Go, Kubernetes"}])
        new, _, after, _, errors = es.build(self.base, plan, *files)
        self.assertEqual((after, errors), (["Skills", "Go, Kubernetes"], []))
        self.assertEqual([p.style.name for p in docx.Document(io.BytesIO(new)).paragraphs[-2:]], ["Heading 1", "Normal"])
        self.assertTrue(self.verify(new, plan, files)["ok"])
        # A line with a link in it is not a safe model to copy.
        plan["changes"][1]["like"] = body
        with self.assertRaisesRegex(ScriptError, "cannot be edited safely"):
            es.build(self.base, plan, *files)

    def test_unapproved_skills_are_refused(self):
        self.load(resumes.simple())
        old = "Python, SQL, Docker, C++"
        files = self.job_files([old])
        for new_line, expected in (
            (old + ", Azure", "'Azure' is not in the old skills section"),  # the user left it out
            (old + ", Advanced Go", "'Advanced Go'"),
            (old + ", C", "'C' is not"),
            (old + ", Python", "more than once"),
            ("Python, SQL, C++", "'Docker' would be removed"),
            ("Tools: " + old, "category 'Tools:' is new"),
        ):
            with self.subTest(new_line):
                errors = es.build(self.base, self.plan_for({old: new_line}), *files)[4]
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(expected, errors[0])
        plan = self.plan_for({old: "Python, SQL, C++"})
        plan["approved_removals"] = ["Docker"]
        *_, summary, errors = es.build(self.base, plan, *files)
        self.assertEqual((summary["removed"], errors), (["Docker"], []))

    def test_rewording(self):
        self.load(resumes.simple())
        old = "Python, SQL, Docker, C++"
        profile, match, _ = self.job_files([old])
        match["keywords"].append({"wording": "Containerization", "decision": "reword", "skill": "Docker"})
        *_, summary, errors = es.build(self.base, self.plan_for({old: "Python, SQL, Containerization, C++"}), profile, match, JD)
        self.assertEqual((summary["reworded"], summary["added"], errors),
                         ([{"from": "Docker", "to": "Containerization"}], [], []))

    def test_unsafe_places_are_refused(self):
        self.load(resumes.skills_with_link())
        old = "Python, SQL, Docker"
        with self.assertRaisesRegex(ScriptError, "cannot be edited safely"):
            es.build(self.base, self.plan_for({old: "Go, " + old}), *self.job_files([old]))

        d = resumes.simple()
        d.paragraphs[-1]._p.append(OxmlElement("w:ins"))
        self.load(d)
        old = "Python, SQL, Docker, C++"
        with self.assertRaisesRegex(ScriptError, "tracked changes"):
            es.build(self.base, self.plan_for({old: "Go, " + old}), *self.job_files([old]))

        files = self.job_files([old])
        for case, message in (({resumes.ACME[0]: "x", old: old}, "work experience"),
                              ({"Jordan Rivers": "x", old: old}, "contact details")):
            with self.assertRaisesRegex(ScriptError, message):
                es.build(self.base, self.plan_for(case), *files)
        plan = self.plan_for({old: old})
        plan["changes"] = [{"block": self.ids["Jordan Rivers"], "text": "x"}]
        with self.assertRaisesRegex(ScriptError, "outside the skills section"):
            es.build(self.base, plan, *files)

    def test_verify_notices_tampering(self):
        new, plan, files, *_ = self.tailor("designed")

        def tamper(part, old, replacement):
            out = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(new)) as source, zipfile.ZipFile(out, "w") as target:
                for item in source.infolist():
                    data = source.read(item)
                    if item.filename == part:
                        self.assertIn(old, data)
                        data = data.replace(old, replacement, 1)
                    target.writestr(item, data)
            return out.getvalue()

        main = "word/document.xml"
        outside, fonts, skills = ("Everything outside the skills section is identical",
                                  "Fonts and styles in the skills section match the original",
                                  "Every skill comes from the resume or the user")
        for args, expected in (
            ((main, b"Senior Engineer", b"Staff Engineer"), outside),
            ((main, b'w:val="48"', b'w:val="50"'), outside),  # only the size of the name
            (("word/styles.xml", b"Georgia", b"Verdana"), outside),
            ((main, b"Go, SQL, ", b"Go, SQL, Azure, "), skills),
            ((main, b'<w:sz w:val="20"/>', b'<w:vanish/><w:sz w:val="20"/>'), fonts),  # hidden text
        ):
            with self.subTest(args[1]):
                self.assertIn(expected, self.failed(self.verify(tamper(*args), plan, files)))
        self.assertFalse(self.verify(b"PK broken", plan, files)["ok"])
        self.base += b"x"
        self.assertEqual(self.failed(self.verify(new, plan, files)), ["The base resume is unchanged"])

    def test_command_line(self):
        new, plan, files, *_ = self.tailor("simple")
        self.verify(new, plan, files)  # writes the input files
        f = self.folder
        out = f / "output" / "resume_acmerockets.docx"

        def run(*mode):
            done = subprocess.run(
                [sys.executable, "-B", es.__file__, f / "base.docx", f / "plan.json", "--profile", f / "profile.json",
                 "--match", f / "match.json", "--jd", f / "jd.json", *mode], capture_output=True)
            self.assertEqual(done.stderr, b"")
            result = json.loads(done.stdout.decode("utf-8"))
            self.assertEqual(done.returncode, 0 if result["ok"] else 1)
            return result

        self.assertTrue(run("--preview")["ok"])
        self.assertFalse(out.exists())
        self.assertTrue(run("--out", out)["ok"])
        self.assertEqual(out.read_bytes(), new)
        self.assertIn("already exists", run("--out", out)["error"])
        self.assertTrue(run("--out", out, "--replace")["ok"])
        self.assertIn("must not be the base", run("--out", f / "base.docx", "--replace")["error"])
        self.assertEqual((f / "base.docx").read_bytes(), self.base)


if __name__ == "__main__":
    unittest.main()
