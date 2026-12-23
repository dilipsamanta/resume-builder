"""Tests the release versioning in .github/scripts/version.py."""

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / ".github" / "scripts" / "version.py"
sys.path.insert(0, str(SCRIPT.parent))
import version as vr  # noqa: E402


class VersionTests(unittest.TestCase):
    def test_kinds_of_change(self):
        for message, expected in {
            "fix: a typo": "patch", "feat: a button": "minor", "feat(jd): read more sites": "minor",
            "Feat: capital": "minor", "breakfix: new profile format": "major", "feat!: drop Node 16": "major",
            "fix(api)!: rename": "major", "fix: x\n\nBREAKING CHANGE: y": "major", "docs: readme": "patch",
            "Merge pull request #4 from a/feature": "patch", "Update README.md": "patch",
            "feature work without a colon": "patch", "fix: mentions feat: later": "patch",
        }.items():
            with self.subTest(message):
                self.assertEqual(vr.change(message), expected)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_releases_in_a_repository(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp)
            (repo / ".github/scripts").mkdir(parents=True)
            (repo / ".claude-plugin").mkdir()
            shutil.copy(SCRIPT, repo / ".github/scripts/version.py")
            (repo / "package.json").write_text('{"name": "x", "version": "0.0.0"}', "utf-8")
            (repo / ".claude-plugin/plugin.json").write_text('{"name": "x"}', "utf-8")

            def git(*args):
                subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=repo,
                               check=True, capture_output=True)

            def run(*args):
                return subprocess.run([sys.executable, str(repo / ".github/scripts/version.py"), *args], check=True,
                                      capture_output=True, encoding="utf-8").stdout.strip()

            def commit(message):
                git("commit", "--allow-empty", "-m", message)

            git("init")
            commit("feat: start")
            self.assertEqual(run(), "0.1.0")
            for messages, expected in (
                (["fix: a"], "0.1.1"), (["docs: b"], "0.1.2"), (["fix: c", "feat: d", "fix: e"], "0.2.0"),
                (["breakfix: f", "feat: g"], "1.0.0"), (["feat: h"], "1.1.0"),
            ):
                git("tag", "v" + run())
                self.assertEqual(run(), vr_tag(repo))  # the released commit keeps its version
                for message in messages:
                    commit(message)
                self.assertEqual(run(), expected)
            self.assertEqual(run("--write"), "1.1.0")
            for name in ("package.json", ".claude-plugin/plugin.json"):
                self.assertEqual(json.loads((repo / name).read_text("utf-8"))["version"], "1.1.0")


def vr_tag(repo):
    tags = subprocess.run(["git", "tag", "--points-at", "HEAD"], cwd=repo, check=True, capture_output=True, encoding="utf-8")
    return tags.stdout.split()[-1][1:]


if __name__ == "__main__":
    unittest.main()
