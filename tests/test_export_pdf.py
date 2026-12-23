"""Run with the plugin's Python. test_real_export needs Microsoft Word or LibreOffice."""

import io
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

import resumes

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import export_pdf as ep  # noqa: E402
from _common import ScriptError  # noqa: E402


def word_installed():
    if sys.platform == "win32":
        import winreg
        try:
            winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Word.Application"))
            return True
        except OSError:
            return False
    return Path("/Applications/Microsoft Word.app").exists()


class PdfTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.docx = Path(temp.name) / "Zoë 山田.docx"
        self.pdf = self.docx.with_suffix(".pdf")
        resumes.simple().save(self.docx)

    def run_main(self, *args):
        with mock.patch.object(sys, "argv", ["export", *map(str, args)]):
            return ep.main()

    def test_count_pages(self):
        plain = b"%PDF- /Type /Pages /Type /Page /Type/Page>>"
        packed = b"%PDF- stream\n" + zlib.compress(b"/Type/Page /Type/Pages") + b"\nendstream"
        self.assertEqual([ep.count_pages(p) for p in (plain, packed, b"%PDF-")], [2, 1, None])

    def test_libreoffice_is_used_when_word_is_not_available(self):
        def fake(source, target):
            target.write_bytes(b"%PDF- /Type /Page ")
            return True
        with mock.patch.object(ep, "with_word", return_value=False), mock.patch.object(ep, "with_libreoffice", fake):
            self.assertEqual(self.run_main(self.docx, "--out", self.pdf)["made_with"], "LibreOffice")

    def test_no_program_gives_manual_steps(self):
        with mock.patch.object(ep, "with_word", return_value=False), \
                mock.patch.object(ep, "with_libreoffice", return_value=False):
            with self.assertRaisesRegex(ScriptError, "Save As"):
                self.run_main(self.docx, "--out", self.pdf)
        self.assertFalse(self.pdf.exists())

    def test_existing_pdf_is_kept(self):
        self.pdf.write_bytes(b"old")
        with self.assertRaisesRegex(ScriptError, "already exists"):
            self.run_main(self.docx, "--out", self.pdf)
        self.assertEqual(self.pdf.read_bytes(), b"old")

    def test_real_export(self):
        before = self.docx.read_bytes()
        out = io.BytesIO()
        long = resumes.simple()
        long.add_page_break()
        long.add_paragraph("Second page")
        long.save(out)
        if not word_installed() and not ep.find_libreoffice():
            self.skipTest("no Word or LibreOffice")
        pdf, program = ep.make_pdf(out.getvalue())
        self.assertIsNotNone(pdf, "Word or LibreOffice is installed but made no PDF")
        self.assertEqual(ep.count_pages(pdf), 2, program)
        self.assertEqual(self.docx.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
