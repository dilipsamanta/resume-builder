"""Create the plugin's private Python environment, or check whether it is ready.

    setup_env.py --data-dir DIR --check   report only; changes nothing
    setup_env.py --data-dir DIR           create or repair the environment

Prints one JSON object. Exit code 0 means the command worked (with --check, read
"ready" for the answer); 1 means it failed, with a plain message in "error".

This file must stay runnable on old Python 3 versions, so that a user whose
default Python is too old gets a helpful message instead of a syntax error.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys

MIN_VERSION = (3, 10)
REQUIREMENTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "requirements.txt")
STAMP_NAME = "build-resume-requirements.sha256"
# Run with "-X utf8": -I ignores PYTHONIOENCODING, and printing a path with
# non-English letters would otherwise crash on Windows.
PROBE = "import sys; print('%d.%d' % sys.version_info[:2]); print(sys.executable)"


class SetupError(Exception):
    """A failure whose message is safe and useful to show to the user."""


def run(command, timeout):
    """Run a command quietly. Returns None if it cannot start or times out."""
    try:
        return subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def candidate_commands():
    """Python commands to try, best first. The running interpreter comes first."""
    commands = [[sys.executable]] if sys.executable else []
    if os.name == "nt":
        commands += [["py", "-3"], ["python"], ["python3"]]
    else:
        commands += [["python3"]]
        commands += [["python3.%d" % minor] for minor in range(14, MIN_VERSION[1] - 1, -1)]
        commands += [["python"]]
    return commands


def find_python():
    """Return the path of a Python that is new enough, or raise SetupError."""
    too_old = None
    for command in candidate_commands():
        # A missing command, or the Microsoft Store placeholder on Windows, fails here.
        result = run(command + ["-I", "-X", "utf8", "-c", PROBE], timeout=30)
        if result is None or result.returncode != 0:
            continue
        lines = result.stdout.decode("utf-8", "replace").splitlines()
        if len(lines) < 2:
            continue
        version = tuple(int(part) for part in lines[0].split("."))
        if version >= MIN_VERSION:
            return lines[1].strip()
        too_old = lines[0]
    found = "Only Python %s was found." % too_old if too_old else "Python was not found."
    raise SetupError("%s Python 3.10 or later is needed. %s" % (found, install_help()))


def install_help():
    if os.name == "nt":
        return (
            "Install it with 'winget install Python.Python.3.13', or from "
            "https://www.python.org/downloads/, then open a new terminal."
        )
    if sys.platform == "darwin":
        return "Install it with 'brew install python', or from https://www.python.org/downloads/."
    return (
        "Install it with your package manager, for example "
        "'sudo apt install python3 python3-venv' or 'sudo dnf install python3'."
    )


def venv_python(venv_dir):
    if os.name == "nt":
        return os.path.join(venv_dir, "Scripts", "python.exe")
    return os.path.join(venv_dir, "bin", "python")


def requirements_hash():
    with open(REQUIREMENTS, "rb") as handle:
        # Ignore line-ending differences between checkouts.
        return hashlib.sha256(handle.read().replace(b"\r\n", b"\n")).hexdigest()


def imports_work(python):
    result = run([python, "-I", "-c", "import docx, lxml.etree"], timeout=60)
    return result is not None and result.returncode == 0


def python_works(python):
    result = run([python, "-I", "-X", "utf8", "-c", PROBE], timeout=30)
    return result is not None and result.returncode == 0


def is_ready(venv_dir):
    try:
        with open(os.path.join(venv_dir, STAMP_NAME), encoding="utf-8") as handle:
            stamp = handle.read().strip()
    except OSError:
        return False
    return stamp == requirements_hash() and imports_work(venv_python(venv_dir))


def create(venv_dir):
    python = venv_python(venv_dir)
    if not python_works(python):
        base = find_python()
        # --clear also repairs an environment left half-built or whose Python was removed.
        result = run([base, "-I", "-m", "venv", "--clear", venv_dir], timeout=300)
        if result is None or result.returncode != 0 or not python_works(python):
            message = "Could not create the Python environment."
            if sys.platform.startswith("linux"):
                message += " On Debian or Ubuntu, run 'sudo apt install python3-venv' and try again."
            else:
                message += " Check that there is free disk space, then try again."
            raise SetupError(message)

    # Wheels only: no compiler is needed, and no package setup code runs.
    result = run(
        [python, "-I", "-m", "pip", "install", "--disable-pip-version-check",
         "--no-input", "--only-binary", ":all:", "-r", REQUIREMENTS],
        timeout=540,
    )
    if result is None:
        raise SetupError("Installing the packages took too long. Check the internet connection and try again.")
    if result.returncode != 0:
        raise SetupError(
            "Could not install the packages from the Python package index. Check the internet "
            "connection and any proxy settings. If those are fine, this computer's Python "
            "version may not have ready-made packages yet; Python 3.13 is known to work."
        )
    if not imports_work(python):
        raise SetupError("The packages were installed but do not load. Delete the plugin's venv folder and try again.")
    with open(os.path.join(venv_dir, STAMP_NAME), "w", encoding="utf-8") as handle:
        handle.write(requirements_hash() + "\n")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Set up the build-resume Python environment.")
    parser.add_argument("--data-dir", required=True, help="the plugin's persistent data folder")
    parser.add_argument("--check", action="store_true", help="report only; change nothing")
    args = parser.parse_args(argv)

    try:
        if not args.data_dir.strip() or "${" in args.data_dir:
            raise SetupError("The plugin data folder was not filled in. Run this through a build-resume skill.")
        venv_dir = os.path.join(os.path.abspath(args.data_dir), "venv")
        ready = is_ready(venv_dir)
        created = False
        if not ready and not args.check:
            try:
                os.makedirs(os.path.dirname(venv_dir), exist_ok=True)
                create(venv_dir)
            except OSError:
                raise SetupError("Could not write to the plugin data folder. Check its permissions and free disk space.")
            ready = created = True
    except SetupError as error:
        print(json.dumps({"ok": False, "error": str(error)}, ensure_ascii=False))
        return 1

    print(json.dumps(
        {"ok": True, "ready": ready, "created": created, "python": venv_python(venv_dir) if ready else None},
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
