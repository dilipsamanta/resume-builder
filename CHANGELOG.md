# Changelog

This file lists the main changes. Every version is on the [releases page](https://github.com/dilipsamanta/resume-builder/releases).

## 0.1.0

First release.

- Reads a Word resume into a reusable profile and asks about anything missing.
- Reads a job description from a link, an open browser page or pasted text.
- Matches the job's skills with the resume, and adds only skills the user confirms.
- Edits only the skills section of a copy, keeps its formatting, and checks the result.
- Installs with `npx build-resume`, which asks for your resume, or from GitHub.
- Optionally exports a PDF with Microsoft Word or LibreOffice.
- Optionally fills in an online application, one approved page at a time. Never submits.

Used from start to finish on Windows 11 only. The automated tests also pass on Linux.
