---
name: start
description: Runs the whole build-resume workflow - reads a base Word resume, tailors its skills section to a job description, checks the result and, if the user wants, helps fill in the online application. Use when the user wants to tailor or build a resume or CV for a specific job, or to continue an earlier build-resume run.
allowed-tools: Read
---

# Build a resume for a job

First read `${CLAUDE_PLUGIN_ROOT}/skills/start/references/rules.md` and follow it throughout.

## Before the steps

1. The workflow keeps its files in `${CLAUDE_PROJECT_DIR}`: `resume/`, `resume-extraction/`, `jd/`, `output/` and `.build-resume/`. If that is the root of a disk or the user's home folder, suggest starting Claude Code in a new folder instead, and ask before going on.
2. If `.build-resume/state.json` exists, read it. It records step 1 under `completed` and steps 2 to 6 for each job under `jobs`. Say what is done, and ask whether to continue with a listed job or start a new one. A new job reuses the saved profile.
3. If the folder is in a git repository and any of those five paths is not in `.gitignore`, explain that they hold personal data and offer to add them. Add them only if the user agrees, and keep everything already in the file.

## Step 0: environment

Read `${CLAUDE_PLUGIN_ROOT}/skills/start/references/environment.md` and follow it, using this setup command:

```
<python> "${CLAUDE_PLUGIN_ROOT}/scripts/setup_env.py" --data-dir "${CLAUDE_PLUGIN_DATA}"
```

## Steps 1 to 6

Run each skill in order. Each one asks for its own confirmation and records itself in `state.json`. If a step cannot be done, say why and stop; never edit a resume by hand in its place.

Step 6 is optional. After step 5, ask whether the user wants help filling in the application form. If not, the work is finished.

| # | Skill | Needs | Produces |
|---|---|---|---|
| 1 | `build-resume:extract-resume` | base resume (.docx) | `resume-extraction/profile.json`, `profile.md` |
| 2 | `build-resume:analyze-jd` | JD link, open page or pasted text | `jd/<company>.json`, `.txt` |
| 3 | `build-resume:match-skills` | outputs of 1 and 2 | `.build-resume/matches/<name>.json`, confirmed skills in the profile |
| 4 | `build-resume:generate-resume` | output of 3 | `output/resume_<companyname>.docx`, optional `.pdf` |
| 5 | `build-resume:verify-resume` | output of 4 | check results and keyword coverage |
| 6 | `build-resume:fill-application` (optional) | a verified resume | a filled form, not submitted |
