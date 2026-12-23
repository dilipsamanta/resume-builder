---
name: extract-resume
description: Reads a Word (.docx) resume and saves the person's contact details, work history and skills as a reusable profile, asking about anything missing instead of guessing. Use when the user wants to load, extract or re-read their base resume for build-resume.
allowed-tools: Read
---

# Extract the resume

First read these two files and follow them throughout:

- `${CLAUDE_PLUGIN_ROOT}/skills/start/references/rules.md`
- `${CLAUDE_PLUGIN_ROOT}/skills/extract-resume/references/fields.md`

All paths below are relative to `${CLAUDE_PROJECT_DIR}`. Run the scripts from that folder.

## 1. Prepare

If this conversation has not checked the environment yet, read `${CLAUDE_PLUGIN_ROOT}/skills/start/references/environment.md` and follow it, using this setup command:

```
<python> "${CLAUDE_PLUGIN_ROOT}/scripts/setup_env.py" --data-dir "${CLAUDE_PLUGIN_DATA}"
```

Below, `PY` is the `python` path that it reports.

If `resume-extraction/profile.json` already exists, do step 5 first.

## 2. Read the resume

If the user has not given a path, look in `resume/`. The installer may have put the base resume there: if there is one `.docx`, use it and tell the user which file it is; if there are several, ask which. Otherwise ask for the path to the base resume. Only `.docx` works; for `.doc` or PDF, ask the user to save it as Word Document (.docx) in Word.

```
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/extract_docx.py" "<resume>" --out ".build-resume/resume-text.json" --copy-to "resume"
```

- The user's file is only read. An exact copy goes to `resume/`.
- If a different copy with the same name is already there, ask before running again with `--replace`.
- Tell the user about any `warnings`.
- Then read all of `.build-resume/resume-text.json`, in parts if it is long. Each block has its text, its place, and hints such as `style`, `list`, `bold` and `links`. In a two-column layout, use `where` to keep the columns apart.

## 3. Draft the profile and ask

Write `resume-extraction/profile.json` in the shape of `${CLAUDE_PLUGIN_ROOT}/schemas/profile.schema.json`, using the rules in `fields.md`. Set `source_file` to the copy in `resume/` and `source_sha256` to the reported `sha256`. Write every key, with status `unconfirmed` for anything not known.

```
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/validate_profile.py" "resume-extraction/profile.json" --text ".build-resume/resume-text.json" --markdown "resume-extraction/profile.md"
```

- `errors`: correct the profile against the resume text. Never change `source` to `user` just to pass the check; that is only for answers the user gave.
- `skipped_lines`: look at those blocks and add any line that belongs to the role description.
- `unresolved`: ask the user about these.
- `date_questions`: ask, do not assume a mistake. Job numbers count from 0. Ask about each one only once.

Ask a few related questions at a time, most important first. Use `AskUserQuestion` for choices and plain text for free answers. Offer "not applicable" for optional fields, and never ask about those again. After each round, save the answers and run the check again. If the user wants to stop, leave the rest `unconfirmed` and say what is still open.

## 4. Confirm and finish

When the check returns `ok`, show a short summary: name and contact details, each job with its dates, the skills by category, and anything unresolved. Link to `resume-extraction/profile.md` for the full version. Ask the user to confirm or correct it, and run the check again after any change.

Once they confirm, write `.build-resume/state.json`, keeping any other steps already recorded in it:

```json
{
  "schema_version": "1.0",
  "original_resume": "<path the user gave>",
  "completed": { "extract-resume": "<today, YYYY-MM-DD>" }
}
```

## 5. When a profile already exists

```
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/validate_profile.py" "resume-extraction/profile.json" --base "<source_file>" --base "<original_resume from state.json>"
```

Leave out the second `--base` if `state.json` does not record it. Show a two or three line summary of the profile, then:

- If every file is `same`, ask whether to reuse the profile or start again.
- If either file is `changed`, say the resume has changed since the profile was made, and recommend extracting again.
- If the original is `missing`, it may have been moved. Mention it and go on with the copy.

To reuse it, ask only about fields that are still `unconfirmed`, then stop. When extracting again, keep the user's earlier answers (`source` is `user`, and `not_applicable` fields), show them once, and ask whether they still hold.
