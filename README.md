# Build Resume

A [Claude Code](https://code.claude.com/docs) plugin that tailors the skills section of your Word resume to a job description, without inventing anything. If you want, it then helps fill in the online application.

- **It never submits an application.** You press Submit yourself.
- **It adds only skills that your resume shows or that you confirm**, and it changes nothing outside the skills section.
- **It never changes your original resume.** All edits go into a copy.
- **Claude processes your resume.** Its content is sent to Anthropic, or to the provider you use Claude through. See [PRIVACY.md](PRIVACY.md).
- **It cannot guarantee results** with applicant tracking systems (ATS) or employers. It reports which of the job's keywords your resume covers, and that is not a score.

## Requirements

- Claude Code
- Python 3.10 or later
- Node.js 18 or later, only for the `npx` installer
- A resume in Word format (`.docx`)
- Optional: the [Claude in Chrome](https://code.claude.com/docs/en/chrome) extension, to read job pages and fill in forms. Without it you can paste the job description, and everything except form filling works.
- Optional: Microsoft Word or LibreOffice, to make a PDF and check the page count

## Install

> The npm package is not published yet. Until it is, install from GitHub as shown below.

With npm, in a terminal:

```
npx build-resume
```

It asks for the path to your resume and for a folder for your job search, copies the resume into that folder, and installs the plugin. The resume stays on your computer until you use it with Claude. Run the same command again to update.

The plain `npm install build-resume` does not install the plugin, because npm hides questions during an install.

Or install from GitHub, inside Claude Code:

```
/plugin marketplace add dilipsamanta/resume-builder
/plugin install build-resume@build-resume-marketplace
```

If the commands do not appear, restart Claude Code.

## Quick start

1. Start Claude Code in the folder that the installer shows, or in a new folder if you installed from GitHub. Use `claude --chrome` if you want the browser steps.
2. Type `/build-resume:start`.
3. It uses the resume you gave the installer. If there is none, give the path to yours. Then give a job link or paste the job description, and answer the questions.

The first run asks before setting up a private Python environment. Your profile is saved, so the next job is quicker.

## Commands

| Command | What it does |
|---|---|
| `/build-resume:start` | Runs all the steps, or continues where you stopped |
| `/build-resume:extract-resume` | Reads your resume and asks about missing details |
| `/build-resume:analyze-jd` | Reads a job description and lists its skills for you to confirm |
| `/build-resume:match-skills` | Compares the job's skills with your resume and asks about the missing ones |
| `/build-resume:generate-resume` | Shows the new skills section and, once you approve, makes the Word file and optional PDF |
| `/build-resume:verify-resume` | Checks the new file against the original and reports keyword coverage |
| `/build-resume:fill-application` | Fills in the application form in Chrome, one approved page at a time |

## Your files

Everything is saved in the folder where you started Claude Code:

| Folder | Contents |
|---|---|
| `resume/` | An exact copy of your resume |
| `resume-extraction/` | Your profile |
| `jd/` | The job descriptions |
| `output/` | The tailored resumes |
| `.build-resume/` | Progress and working files |

They hold personal data, so do not put them in a shared or public repository. To delete your data, delete these folders.

## Uninstall

If you installed with npm:

```
npx build-resume uninstall
```

If you installed from GitHub, inside Claude Code:

```
/plugin uninstall build-resume@build-resume-marketplace
/plugin marketplace remove build-resume-marketplace
```

Either way also removes the private Python environment. It does not remove the folders above.

## Known limits

- Used with Claude from start to finish only on Windows 11. The automated tests run on Windows and Linux, including PDF export with LibreOffice. macOS is not tested regularly, and PDF export with Word on a Mac has not been tested.
- Form filling has been tested only on a local practice form, not on a real job site. Watch the browser while it works.
- The rules about forms, such as never pressing Submit, are instructions that Claude follows. They are not a technical lock.
- It reads `.docx` only. For `.doc` or PDF, save the file as `.docx` in Word first.
- It stops and explains if it cannot edit your skills section safely, for example if a skill is a link or has tracked changes.
- If you edit the tailored file afterwards, the check that nothing else changed will fail.

## Troubleshooting

| Problem | What to do |
|---|---|
| Python is not found | Install it from [python.org](https://www.python.org/downloads/), open a new terminal and restart Claude Code. On Debian or Ubuntu, also install `python3-venv`. |
| Setup cannot download packages | Check your connection or proxy, then run the command again. |
| A file is locked | Close it in Word and try again. |
| Chrome is not connected | Run `/chrome` and choose "Reconnect extension". |
| No PDF is made | Open the Word file and use File > Save As > PDF. |

## Tests

The tests use fictional people and companies. From the plugin's folder, in a Python environment that has `scripts/requirements.txt` installed:

```
python -m unittest discover -s tests
```

`tests/mock_form/server.py` serves a practice application form that records every action, for supervised tests of form filling.

## Releases

Every merge to `main` that passes the tests becomes the latest release. The commit messages since the last release set the version:

| Message starts with | Meaning | Example |
|---|---|---|
| `fix:` | A fix | 1.4.2 → 1.4.3 |
| `feat:` | A new feature | 1.4.2 → 1.5.0 |
| `breakfix:` or `feat!:` | A breaking change | 1.4.2 → 2.0.0 |

Any other message counts as a fix. Pull requests squashed into one commit use the pull request's title.

## Licence

[MIT](LICENSE)
