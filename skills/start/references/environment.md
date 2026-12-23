# Python environment

The scripts run in a private environment, so nothing is installed into the user's own Python. The skill that sent you here gives the setup command.

## Check

1. Find a Python command that works, and use it as `<python>` in the setup command. On Windows try `py -3`, then `python`. On macOS and Linux try `python3`, then `python`. On Windows, `python3` is often only a Microsoft Store placeholder.
2. Run the setup command with `--check` added. This changes nothing.
3. If `ready` is true, use the path in `python` to run every other script.

## Set up

If `ready` is false, tell the user before doing anything: "I need to set up a private Python environment. This downloads three packages (python-docx, lxml and typing_extensions) from the Python package index. None of your resume data is sent." Then run the setup command without `--check`, with a 10-minute timeout.

If it fails, show the user the `error` text.

## If no Python works

Give the user the step for their system, then ask them to open a new terminal and restart Claude Code:

- Windows: `winget install Python.Python.3.13`, or https://www.python.org/downloads/
- macOS: `brew install python`, or https://www.python.org/downloads/
- Debian or Ubuntu: `sudo apt install python3 python3-venv`
- Fedora: `sudo dnf install python3`

## Running scripts

- Put every path in double quotes, because folder names can contain spaces.
- In PowerShell, start a quoted program path with `&`, for example `& "C:/.../python.exe" "C:/.../script.py"`.
- Each script prints JSON. A non-zero exit code means it failed; `error` says why.
