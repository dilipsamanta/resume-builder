---
name: verify-resume
description: Checks a tailored resume made by build-resume - that nothing outside the skills section changed, every skill is backed by the resume or the user, and the formatting is intact - and reports keyword coverage. Use after generating a tailored resume, or when the user asks to check one.
allowed-tools: Read
---

# Verify the tailored resume

First read `${CLAUDE_PLUGIN_ROOT}/skills/start/references/rules.md` and follow it.

All paths below are relative to `${CLAUDE_PROJECT_DIR}`. Run the script from that folder. `PY` is the plugin's Python. If this conversation has not checked the environment yet, read `${CLAUDE_PLUGIN_ROOT}/skills/start/references/environment.md` and follow it, using this setup command:

```
<python> "${CLAUDE_PLUGIN_ROOT}/scripts/setup_env.py" --data-dir "${CLAUDE_PLUGIN_DATA}"
```

`<name>` is the job's file name in `jd/`, without `.json`. `BASE` is the profile's `source_file`. If `output/resume_<name>.docx` or `.build-resume/plans/<name>.json` is missing, ask the user to run `/build-resume:generate-resume` first, and stop.

## 1. Run the checks

```
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/verify_docx.py" "BASE" "output/resume_<name>.docx" ".build-resume/plans/<name>.json" --profile "resume-extraction/profile.json" --match ".build-resume/matches/<name>.json" --jd "jd/<name>.json" --pages
```

`--pages` makes two temporary PDFs and can take a minute.

## 2. Report

List every check with its result: pass, FAIL or not checked. Say so plainly when something was not checked.

**If any check fails**, say the file is not ready to use, and which check failed. Do not present it as finished or offer a PDF.

- If the user edited the file in Word after it was made, the "identical" check fails. Explain that, and offer to generate it again. Their own edits would be lost, so ask first.
- If the page count has grown, go back to `generate-resume` and shorten or rearrange the section with the user.
- For anything else, go back to `generate-resume` and correct the plan. Never repair the Word file by hand.

**If all checks pass**, also report:

- **Keyword coverage**, for example "required: 9 of 14, now 12 of 14", with the remaining gaps. It counts the JD's exact wording anywhere in the resume. It is not a score, and it does not mean the resume will be selected.
- **Skills not shown in any job:** nothing in the work experience supports these, so interviewers may ask about them.
- **Notes** about the layout, if there are any.

Link to the finished file, and suggest that the user looks through it in Word before sending it.

Then record `"verify-resume": "<today, YYYY-MM-DD>"` for this job in `.build-resume/state.json`, keeping everything already there. Record it only when no check failed.
