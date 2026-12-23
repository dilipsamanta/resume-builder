---
name: match-skills
description: Compares the confirmed job description keywords with the whole resume, sorts them into present, different wording, elsewhere or missing, and asks which missing skills the user really has. Use after a resume and a job description have been loaded with build-resume, or when the user asks how well their resume matches that job.
allowed-tools: Read
---

# Match skills

First read `${CLAUDE_PLUGIN_ROOT}/skills/start/references/rules.md` and follow it. Rule 1 matters most here: a skill goes in only if the resume shows it or the user confirms it.

All paths below are relative to `${CLAUDE_PROJECT_DIR}`. Run the scripts from that folder. `PY` is the plugin's Python. If this conversation has not checked the environment yet, read `${CLAUDE_PLUGIN_ROOT}/skills/start/references/environment.md` and follow it, using this setup command:

```
<python> "${CLAUDE_PLUGIN_ROOT}/scripts/setup_env.py" --data-dir "${CLAUDE_PLUGIN_DATA}"
```

## 1. Check what is there

- No `resume-extraction/profile.json`: ask the user to run `/build-resume:extract-resume` first, and stop.
- No file in `jd/`: ask the user to run `/build-resume:analyze-jd` first, and stop.
- More than one job in `jd/`: use the one just analyzed in this conversation; otherwise ask which one. `<name>` below is its file name without `.json`.
- No `.build-resume/resume-text.json`: make it again from the profile's `source_file`:

```
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/extract_docx.py" "<source_file>" --out ".build-resume/resume-text.json"
```

## 2. Draft

```
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/match_skills.py" "jd/<name>.json" "resume-extraction/profile.json" --text ".build-resume/resume-text.json" --out ".build-resume/matches/<name>.json"
```

If a match file already exists, use `--check` in place of `--out` and continue with what is undecided.

| status | Meaning | decision |
|---|---|---|
| `present` | In the skills section, in the JD's wording | `keep` |
| `different_wording` | The same skill, listed under another name | `reword` or `keep` |
| `elsewhere` | Shown in the resume, but not listed as a skill | `add` or `leave_out` |
| `missing` | Not found | `add` (only if the user confirms it) or `leave_out` |

The script matches words, not meaning. Read the resume text and correct the draft:

- **Too much:** for `elsewhere`, read each block. The text must show that the person used the skill. "Excel at teamwork", "migrated away from Oracle" or "learning Rust" do not. Change those to `missing`, with `blocks` empty.
- **Too little:** if a `missing` skill is in the resume under a name the script does not know, change it to `different_wording` or `elsewhere`, with the `skill` or `blocks` that show it.
- **Similar is not the same.** AWS is not Azure, Java is not JavaScript, and a specific product does not prove a general skill. If in doubt, leave it `missing` and ask.

Do not decide anything for the user. Leave `decision` as `undecided` until they answer.

## 3. Ask

1. Show the four groups as a short table. For `elsewhere`, quote the line that shows the skill.
2. Ask about the `different_wording` and `elsewhere` suggestions together. The user can accept all of them or pick some.
3. For `missing`, list the skills, required ones first, and ask which ones the user really has, and for each one, where and how they used it. Do not press for a yes, and do not suggest an answer. "None of these" is a good answer.

A skill from the user needs a real place of use. If they only say "yes", ask where. Studying it counts if they say so; record it that way.

For each confirmed `missing` skill, add it to `skills` in `resume-extraction/profile.json` with the JD's wording as `name`, `source` `user`, and their own words as `evidence`. Then set the decisions in the match file, and use `leave_out` for everything the user does not have or want. A `missing` skill that already has the decision `add` was confirmed for an earlier job: mention it, but do not ask for evidence again.

## 4. Check and report

```
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/validate_profile.py" "resume-extraction/profile.json" --text ".build-resume/resume-text.json" --markdown "resume-extraction/profile.md"
"PY" "${CLAUDE_PLUGIN_ROOT}/scripts/match_skills.py" "jd/<name>.json" "resume-extraction/profile.json" --text ".build-resume/resume-text.json" --check ".build-resume/matches/<name>.json"
```

Correct any `errors` against the resume and the user's answers, never by inventing evidence. When nothing is `undecided`, report:

- **Coverage**, for example "required: 9 of 14 now, 12 of 14 after the update". It counts the JD's exact wording anywhere in the resume. It is not a score or a prediction.
- **Gaps:** the skills left out, stated plainly.
- **Not shown in any job:** skills with nothing in the work experience to support them. Interviewers may ask about these.

Say that nothing in the resume has changed yet. Then record `"match-skills": "<today, YYYY-MM-DD>"` for this job in `.build-resume/state.json`, keeping everything already there.
