"""Make a PDF from a Word file, with Microsoft Word or else LibreOffice.

    export_pdf.py FILE.docx --out FILE.pdf [--replace]

The file is copied to a temporary folder first, so the original is never opened.
Everything happens on this computer.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

from _common import ScriptError, read_bytes, run_main, write_bytes

TIMEOUT = 100

WINDOWS_WORD = r"""
$ErrorActionPreference = 'Stop'
$word = New-Object -ComObject Word.Application
try {
  $word.Visible = $false
  $word.DisplayAlerts = 0
  $word.AutomationSecurity = 3
  $document = $word.Documents.Open($env:BUILD_RESUME_IN, $false, $true, $false)
  $document.ExportAsFixedFormat($env:BUILD_RESUME_OUT, 17)
  $document.Close(0)
} finally {
  $word.Quit()
}
"""

MAC_WORD = """
on run argv
  tell application "Microsoft Word"
    set wasRunning to running
    open POSIX file (item 1 of argv)
    set theDocument to active document
    save as theDocument file name (item 2 of argv) file format format PDF
    close theDocument saving no
    if not wasRunning then quit
  end tell
end run
"""


def run(command, **env):
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=TIMEOUT, env={**os.environ, **env})
        return done.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def with_word(source, target):
    if sys.platform == "win32":
        shell = shutil.which("powershell") or shutil.which("pwsh")
        return bool(shell) and run([shell, "-NoProfile", "-NonInteractive", "-Command", WINDOWS_WORD],
                                   BUILD_RESUME_IN=str(source), BUILD_RESUME_OUT=str(target))
    if sys.platform == "darwin" and Path("/Applications/Microsoft Word.app").exists():
        return run(["osascript", "-e", MAC_WORD, str(source), str(target)])
    return False


def find_libreoffice():
    places = [shutil.which("soffice"), shutil.which("libreoffice"),
              "/Applications/LibreOffice.app/Contents/MacOS/soffice"]
    places += [Path(os.environ[name]) / "LibreOffice/program/soffice.exe"
               for name in ("ProgramFiles", "ProgramFiles(x86)") if name in os.environ]
    return next((str(place) for place in places if place and Path(place).exists()), None)


def with_libreoffice(source, target):
    program = find_libreoffice()
    # Its own profile folder, so that an open LibreOffice window does not get in the way.
    profile = (source.parent / "profile").as_uri()
    return bool(program) and run([program, "--headless", f"-env:UserInstallation={profile}",
                                  "--convert-to", "pdf", "--outdir", str(target.parent), str(source)])


def count_pages(pdf):
    """Count page objects, also inside compressed parts of the file. None if none are found."""
    parts = [pdf]
    for match in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", pdf, re.DOTALL):
        try:
            parts.append(zlib.decompressobj().decompress(match.group(1)))
        except zlib.error:
            pass
    return sum(len(re.findall(rb"/Type\s*/Page(?![A-Za-z])", part)) for part in parts) or None


def make_pdf(data):
    """Return (pdf bytes, program name), or (None, None) if no program could make one."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        source, target = Path(temp).resolve() / "resume.docx", Path(temp).resolve() / "resume.pdf"
        source.write_bytes(data)
        for name, convert in (("Microsoft Word", with_word), ("LibreOffice", with_libreoffice)):
            target.unlink(missing_ok=True)
            if convert(source, target) and target.exists() and target.read_bytes()[:5] == b"%PDF-":
                return target.read_bytes(), name
    return None, None


def main():
    parser = argparse.ArgumentParser(description="Make a PDF from a Word file.")
    parser.add_argument("docx", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--replace", action="store_true", help="replace an existing PDF")
    args = parser.parse_args()

    if args.out.suffix.lower() != ".pdf":
        raise ScriptError("The output file must end in .pdf.")
    if args.out.exists() and not args.replace:
        raise ScriptError("The PDF already exists. Ask the user whether to replace it, then run again with --replace.")
    pdf, program = make_pdf(read_bytes(args.docx, "Word file"))
    if pdf is None:
        raise ScriptError(
            "No PDF was made: neither Microsoft Word nor LibreOffice could be used on this computer. To make it by "
            "hand, open the Word file and use File, Save As (or Export), PDF."
        )
    write_bytes(args.out, pdf, "PDF")
    return {"ok": True, "saved": args.out.as_posix(), "made_with": program, "pages": count_pages(pdf)}


if __name__ == "__main__":
    run_main(main)
