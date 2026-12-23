"""Work out the next version from the commit messages, and write it into the package.

    version.py            print the version; changes nothing
    version.py --write    also write it into package.json and plugin.json

Every merge to main gets a version. The largest change since the last release decides:

    breakfix: ...   or feat!: ...   a breaking change     1.4.2 -> 2.0.0
    feat: ...                       a new feature         1.4.2 -> 1.5.0
    fix: ... or anything else       a fix                 1.4.2 -> 1.4.3

Released versions are git tags such as v1.4.2. The repository itself holds no real version.
On GitHub Actions, "version" and "new" (true or false) also become step outputs.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIRST = (0, 1, 0)
# A type, an optional scope such as (jd), and an optional "!", as in "feat(jd)!: text".
SUBJECT = re.compile(r"(\w+)(?:\([^)]*\))?(!)?:", re.ASCII)


def change(message):
    """Return "major", "minor" or "patch" for one commit message."""
    subject = SUBJECT.match(message.strip())
    kind = subject.group(1).lower() if subject else ""
    if kind == "breakfix" or (subject and subject.group(2)) or re.search(r"^BREAKING[ -]CHANGE:", message, re.M):
        return "major"
    return "minor" if kind == "feat" else "patch"


def bump(version, messages):
    major, minor, patch = version
    changes = {change(message) for message in messages}
    if "major" in changes:
        return major + 1, 0, 0
    if "minor" in changes:
        return major, minor + 1, 0
    return major, minor, patch + 1


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True, encoding="utf-8").stdout


def next_version():
    """Return (version, is_new). It is not new if this commit is already part of a release."""
    tags = [re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", tag) for tag in git("tag").split()]
    released = max((tuple(map(int, tag.groups())) for tag in tags if tag), default=None)
    if released is None:
        return FIRST, True
    messages = [text for text in git("log", "--format=%B%x00", "v%d.%d.%d..HEAD" % released).split("\0") if text.strip()]
    return (bump(released, messages), True) if messages else (released, False)


def write(version):
    for name in ("package.json", ".claude-plugin/plugin.json"):
        path = ROOT / name
        data = json.loads(path.read_text("utf-8"))
        data["version"] = version
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", "utf-8")


def main():
    numbers, new = next_version()
    version = "%d.%d.%d" % numbers
    if "--write" in sys.argv[1:]:
        write(version)
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as output:
            output.write("version=%s\nnew=%s\n" % (version, str(new).lower()))
    print(version)


if __name__ == "__main__":
    main()
