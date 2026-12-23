"""Shared by the build-resume scripts: JSON output, plain errors, safe file access."""

import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path


class ScriptError(Exception):
    """A failure whose message is safe to show: plain words, no personal data."""


def run_main(main):
    """Run main(), print its result as JSON, and exit. A result with ok=False exits 1."""
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        result = main()
    except ScriptError as error:
        result = {"ok": False, "error": str(error)}
    except Exception as error:  # The text of an unexpected error could hold resume content.
        result = {"ok": False, "error": f"Unexpected problem ({type(error).__name__})."}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result["ok"] else 1)


def read_bytes(path, what):
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        raise ScriptError(f"The {what} was not found. Check the path.") from None
    except OSError as error:
        if Path(path).is_dir():
            raise ScriptError(f"The path given for the {what} is a folder, not a file.") from None
        if isinstance(error, PermissionError):
            raise ScriptError(
                f"The {what} is locked or not readable. If it is open in Word, close it and try again."
            ) from None
        raise ScriptError(f"The {what} could not be read.") from None


def read_json(path, what):
    try:
        return json.loads(read_bytes(path, what).decode("utf-8-sig"))
    except ValueError:
        raise ScriptError(f"The {what} is not valid JSON in UTF-8.") from None


def write_bytes(path, data, what):
    """Write through a temporary file, so a failure never leaves a half-written file."""
    path = Path(path)
    temp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle, temp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        os.replace(temp, path)
    except OSError:
        if temp and os.path.exists(temp):
            os.unlink(temp)
        raise ScriptError(
            f"The {what} could not be saved. If it is open in another program, close it and try again."
        ) from None


def tidy(text):
    """One spelling for the same text: normal accents, single spaces."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def term_pattern(term):
    """A regular expression that finds a skill as a whole word in tidy() text.

    "Java" does not match "JavaScript", and "C" does not match "C++" or "C#".
    A plural "s" is accepted. Names of one or two letters (Go, R, C) are also
    ordinary words or initials, so they must match in upper and lower case and
    must not be part of a hyphenated word such as "go-to-market".
    """
    term = tidy(term)
    short = len(term) <= 2
    before = after = ""
    if term[:1].isascii() and term[:1].isalnum():
        before = r"(?<![\w&-])" if short else r"(?<!\w)"
    if term[-1:].isascii() and term[-1:].isalnum():
        after = r"(?![\w+#&-])" if short else r"(?![\w+#])"
    plural = "s?" if term[-1:].isascii() and term[-1:].isalpha() and not short else ""
    return f"(?{'' if short else 'i'}:{before}{re.escape(term)}{plural}{after})"


def file_slug(name):
    """Lower case, letters and digits only, for file names: "Acme Corp." gives acmecorp."""
    slug = "".join(c for c in unicodedata.normalize("NFC", name).lower() if c.isalnum())[:60]
    if re.fullmatch(r"con|prn|aux|nul|(com|lpt)[0-9]", slug):
        slug += "company"  # Windows reserves these names.
    return slug


def sha256(data):
    return hashlib.sha256(data).hexdigest()
