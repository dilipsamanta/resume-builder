"""Tests bin/build-resume.js with a stand-in for the claude command, so nothing is really installed."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js is not installed")
class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name) / "José home"
        tools = Path(temp.name) / "tools"
        self.home.mkdir()
        tools.mkdir()
        self.log = Path(temp.name) / "claude.log"
        if os.name == "nt":
            (tools / "claude.cmd").write_text('@echo off\necho %*>>"%CLAUDE_LOG%"\n', "utf-8")
        else:
            fake = tools / "claude"
            fake.write_text('#!/bin/sh\necho "$@" >> "$CLAUDE_LOG"\n', "utf-8")
            fake.chmod(0o755)
        self.env = {**os.environ, "HOME": str(self.home), "USERPROFILE": str(self.home), "CLAUDE_LOG": str(self.log),
                    "PATH": str(tools) + os.pathsep + os.environ["PATH"]}
        self.resume = self.home / "My Resume.docx"
        self.resume.write_bytes(b"PK first")
        self.plugin = self.home / ".build-resume-plugin"

    def run_it(self, *args, answers=""):
        return subprocess.run([NODE, str(ROOT / "bin" / "build-resume.js"), *args], input=answers, env=self.env,
                              capture_output=True, encoding="utf-8", timeout=60)

    def test_asks_for_the_resume(self):
        wrong = self.home / "resume.pdf"
        wrong.write_bytes(b"%PDF")
        result = self.run_it(answers=f'{wrong}\n{self.home / "none.docx"}\n"{self.resume}"\n\n')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertIn("Only Word files", result.stdout)
        self.assertIn("not found", result.stdout)
        self.assertEqual((self.home / "job-search/resume/My Resume.docx").read_bytes(), b"PK first")
        self.assertEqual(self.resume.read_bytes(), b"PK first")
        self.assertTrue((self.plugin / "skills/start/SKILL.md").is_file())
        calls = self.log.read_text("utf-8", errors="replace")
        self.assertIn("marketplace", calls)
        self.assertIn("build-resume@build-resume-marketplace", calls)

    def test_never_replaces_a_resume_without_a_yes(self):
        folder = self.home / "jobs"
        self.assertEqual(self.run_it("--resume", str(self.resume), "--folder", str(folder)).returncode, 0)
        self.resume.write_bytes(b"PK second")
        copy = folder / "resume/My Resume.docx"
        self.run_it("--resume", str(self.resume), "--folder", str(folder))
        self.assertEqual(copy.read_bytes(), b"PK first")
        self.run_it("--folder", str(folder), answers=f"{self.resume}\nn\n")
        self.assertEqual(copy.read_bytes(), b"PK first")
        self.run_it("--folder", str(folder), answers=f"{self.resume}\ny\n")
        self.assertEqual(copy.read_bytes(), b"PK second")

    def test_uninstall_keeps_the_users_files(self):
        self.run_it("--resume", str(self.resume))
        self.assertEqual(self.run_it("uninstall").returncode, 0)
        self.assertFalse(self.plugin.exists())
        self.assertTrue((self.home / "job-search/resume/My Resume.docx").is_file())

    def test_leaves_a_folder_it_did_not_make(self):
        self.plugin.mkdir()
        (self.plugin / "mine.txt").write_text("keep", "utf-8")
        for command in (["--yes"], ["uninstall"]):
            self.assertEqual(self.run_it(*command).returncode, 1)
            self.assertTrue((self.plugin / "mine.txt").is_file())

    def test_stops_when_no_answer_comes(self):
        self.assertEqual(self.run_it().returncode, 1)
        self.assertFalse(self.plugin.exists())


if __name__ == "__main__":
    unittest.main()
