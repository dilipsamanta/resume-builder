# Privacy

This plugin handles personal data: your name, contact details, work history and the jobs you apply for.

## Where your data goes

- **Your computer.** The plugin saves its files in the folder where you started Claude Code. The [README](README.md#your-files) lists them.
- **Claude.** Claude Code reads your resume and the job description to do the work, so their content is sent to Anthropic, or to the cloud provider you use Claude through. The terms of your Claude account apply. See [how Claude Code uses data](https://code.claude.com/docs/en/data-usage).
- **An employer's website**, only if you ask for help filling in an application. You approve the details first, and again before each page is saved. Saving a page may send it to the employer, even if you never submit the application.

The plugin has no server, no analytics and no tracking. Its authors receive nothing.

## Network use

The scripts and the npm installer make no network calls with your data. The installer only copies your resume into a folder on your computer. During setup, `pip` downloads three packages (python-docx, lxml and typing_extensions) from the Python package index. None of your data is part of that request.

## What is not saved

- Answers about work authorisation, visa sponsorship, salary, notice period, relocation, criminal history, gender, ethnicity, disability, veteran status, referrals and how you heard about the job are entered in the form, but not saved in the plugin's files.
- Claude is instructed never to enter passwords, one-time codes, government ID numbers or bank details. Type those in the browser yourself, not in the chat.

Claude Code keeps its own history of your conversations on your computer, and that includes what you type in the chat, such as those answers. [Its documentation](https://code.claude.com/docs/en/data-usage) explains how long it is kept.

## Deleting your data

Delete the five folders listed in the [README](README.md#your-files). Uninstalling the plugin does not delete them.
