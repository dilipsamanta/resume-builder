---
name: generate-resume
description: Creates a tailored copy of the Word resume in which only the skills section changes, after showing the before and after for approval, with an optional PDF. Use after build-resume has matched skills to a job, or when the user asks to produce the tailored resume file.
allowed-tools: Read
---

# Generate the tailored resume

First read `${CLAUDE_PLUGIN_ROOT}/skills/start/references/rules.md` and follow it. Rules 1 to 3 matter most here.

All paths below are relative to `${CLAUDE_PROJECT_DIR}`. Run the scripts from that folder. `PY` is the plugin's Python. If this conversation has not checked the environment yet, read `${CLAUDE_PLUGIN_ROOT}/skills/start/references/environment.md` and follow it, using this setup command:

```
<python> "${CLAUDE_PLUGIN_ROOT}/scripts/setup_env.py" --data-dir "${CLAUDE_PLUGIN_DATA}"
```

## 1. Check what is there

`<name>` is the job's file name in `jd/`, without `.json`. If there is more than one job and it is not clear which is meant, ask.

If `.build-resume/matches/<name>.json` is missing, or any keyword in it is `undecided`, ask the user to run `/build-resume:match-skills` first, and stop.

`BASE` is the profile's `source_file`.

## 2. Find the skills section

Read `.build-resume/resume-text.json`. Find the blocks that list the skills, without their heading. In a table or two-column layout, use `where` to stay in the right cell. If it is unclear where the section starts or ends, or there are two of them, show the user the text and ask.

If there is no skills section, ask where to put one, and suggest a place.

## 3. Draft the plan

Write `.build-resume/plans/<name>.json`:

```json
{
  "schema_version": "1.0",
  "source_sha256": "<from the profile>",
  "section": { "first": 9, "last": 10 },
  "changes": [
    { "block": 9, "text": "Languages: Go, Python" },
    { "after": 10, "text": "Docker" },
    { "remove": 11 }
  ],
  "approved_removals": [],
  "approved_labels": []
}
```

- `block` gives an existing paragraph its new text. `after` adds a paragraph below that block, formatted like it, or like the block in `like`.
- With no skills section, use `"section": { "after": <block> }` and only `after` changes. Give the heading `"like"` another heading and the skills `"like"` a plain paragraph that has no link in it.

How to write the section:

- Put the skills most relevant to this job first, required ones before preferred ones.
- Apply the decisions in the match file: `add`, and `reword` to the JD's exact wording. Add nothing else.
- Keep the original form: the same separators, tabs, bullets and category labels, and about the same length. In a table or tabbed columns, spread new skills so that no line becomes much longer.
- Keep every existing skill, unless the user agrees to drop it. Then list it in `approved_removals`. A new category label also needs the user's agreement, in `approved_labels`.
- Do not add years, levels or adjectives, and do not repeat a skill to raise its count.

## 4. Preview and get approval

```
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/edit_skills.py" "BASE" ".build-resume/plans/<name>.json" --profile "resume-extraction/profile.json" --match ".build-resume/matches/<name>.json" --jd "jd/<name>.json" --preview
```

- `errors`: correct the plan. Never get around an error by changing the match file or the profile without the user's answer.
- If it says the section cannot be edited safely, stop and explain why. Suggest what the user can change in Word, such as turning a link into plain text, and then extracting again. Do not edit the file another way.

Show the section before and after, and list what was added, reworded, moved and removed. Ask the user to approve it. Change the plan and preview again if they want something different.

## 5. Create the file

After a clear yes, run the same command with `--out "output/resume_<name>.docx"` in place of `--preview`.

If the file already exists, ask whether to replace it (`--replace`) or to add the job title to the name. If it is open in Word, ask the user to close it.

Then run `/build-resume:verify-resume` straight away. Do not call the file finished before it passes.

## 6. PDF

When the checks have passed, ask: "Would you also like a PDF version?" If yes:

```
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/export_pdf.py" "output/resume_<name>.docx" --out "output/resume_<name>.pdf"
```

If `made_with` is LibreOffice, say that fonts and spacing may differ slightly from Word. If no program was found, pass on the steps for exporting from Word by hand.

Record `"generate-resume": "<today, YYYY-MM-DD>"` for this job in `.build-resume/state.json`, keeping everything already there.
