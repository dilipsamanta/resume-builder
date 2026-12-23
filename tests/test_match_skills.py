"""Run with the plugin's Python:  python -m unittest discover -s tests -v"""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import match_skills as ms  # noqa: E402
from test_validate_jd import keyword, make_jd  # noqa: E402
from test_validate_profile import TEXT, make_profile  # noqa: E402

# TEXT lists the skills Python, C++ and Docker, and one job mentions Kubernetes.
JD = make_jd(keywords=[
    keyword("Python"),
    keyword("Containers", variants=["Docker"]),
    keyword("Kubernetes", variants=["K8s"]),
    keyword("Azure"),
    keyword("C", "preferred"),
])


def skill(name, source="resume", evidence=""):
    return {"name": name, "category": "", "source": source, "evidence": evidence}


class MatchTests(unittest.TestCase):
    def setUp(self):
        self.profile = make_profile()
        self.profile["skills"] = [skill("Python"), skill("C++"), skill("Docker")]
        self.resume = ms.Resume(self.profile, TEXT)
        self.entries = ms.draft(JD, self.resume)

    def entry(self, wording):
        return next(e for e in self.entries if e["wording"] == wording)

    def problems(self):
        return ms.check(JD, self.resume, {"keywords": self.entries})

    def confirm(self, name):
        self.profile["skills"].append(skill(name, "user", "Used at Boreal Software in 2018"))
        self.resume = ms.Resume(self.profile, TEXT)

    def test_draft(self):
        self.assertEqual([(e["status"], e["skill"], e["blocks"]) for e in self.entries], [
            ("present", "Python", []),
            ("different_wording", "Docker", []),
            ("elsewhere", "", [6]),
            ("missing", "", []),
            ("missing", "", []),  # C is not C++
        ])
        self.assertEqual(self.problems(), [])

    def test_missing_skill_needs_the_users_confirmation(self):
        self.entry("Azure")["decision"] = "add"
        self.assertIn("confirmation", self.problems()[0])
        self.confirm("AWS")  # a similar skill is not the same skill
        self.assertEqual(len(self.problems()), 1)
        self.confirm("Azure")
        self.assertEqual(self.problems(), [])

    def test_skill_confirmed_for_an_earlier_job_is_reused(self):
        self.confirm("Azure")
        self.entries = ms.draft(JD, self.resume)
        self.assertEqual((self.entry("Azure")["status"], self.entry("Azure")["decision"]), ("missing", "add"))

    def test_false_claims_are_caught(self):
        for change in (
            {"status": "present", "skill": "Azure", "decision": "keep"},  # not in the resume
            {"status": "present", "skill": "Python", "decision": "keep"},  # a different skill
            {"status": "elsewhere", "blocks": [], "decision": "add"},  # no evidence
            {"status": "elsewhere", "blocks": [99], "decision": "add"},
            {"decision": "keep"},
            {"requirement": "preferred"},
        ):
            with self.subTest(change):
                self.entries = ms.draft(JD, self.resume)
                self.entry("Azure").update(change)
                self.assertEqual(len(self.problems()), 1, self.problems())
        self.entries = ms.draft(JD, self.resume)[1:]
        self.assertIn("do not match", self.problems()[0])

    def test_report(self):
        self.confirm("Azure")
        self.entry("Containers")["decision"] = "reword"
        self.entry("Kubernetes")["decision"] = "add"
        self.entry("Azure")["decision"] = "add"
        self.entry("C")["decision"] = "leave_out"
        result = ms.report(JD, self.resume, self.entries)
        # Python, and Kubernetes in a job description, were already in the resume.
        self.assertEqual(result["coverage"], {"required": {"total": 4, "before": 2, "after": 4},
                                              "preferred": {"total": 1, "before": 0, "after": 0}})
        self.assertEqual((result["gaps"], result["undecided"]), (["C"], []))
        self.assertEqual(result["not_shown_in_any_job"], ["Python", "Containers", "Azure"])

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "Zoë 山田"
            folder.mkdir()

            def run(jd, *mode, text=TEXT):
                for name, data in (("jd.json", jd), ("p.json", self.profile), ("t.json", text)):
                    (folder / name).write_text(json.dumps(data, ensure_ascii=False), "utf-8")
                done = subprocess.run(
                    [sys.executable, "-B", ms.__file__, folder / "jd.json", folder / "p.json",
                     "--text", folder / "t.json", *mode], capture_output=True)
                self.assertEqual(done.stderr, b"")
                result = json.loads(done.stdout.decode("utf-8"))
                self.assertEqual(done.returncode, 0 if result["ok"] else 1)
                return result

            out = folder / "matches" / "acme.json"
            unconfirmed = copy.deepcopy(JD)
            unconfirmed["confirmed_by_user"] = False
            self.assertIn("not confirmed", run(unconfirmed, "--out", out)["error"])
            self.assertIn("different version", run(JD, "--out", out, text={**TEXT, "sha256": "0" * 64})["error"])
            self.assertEqual(run(JD, "--out", out)["undecided"], ["Containers", "Kubernetes", "Azure", "C"])
            self.assertIn("already exists", run(JD, "--out", out)["error"])
            self.assertTrue(run(JD, "--check", out)["ok"])


if __name__ == "__main__":
    unittest.main()
