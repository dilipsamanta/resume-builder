#!/usr/bin/env node
/*
 * Installs the build-resume plugin into Claude Code and asks for the user's resume.
 *
 *   npx build-resume                                   ask, then install
 *   npx build-resume --resume FILE --folder DIR        install without asking
 *   npx build-resume uninstall                         remove the plugin; keeps the user's files
 *
 * The resume is only copied to a folder on this computer. This script sends nothing anywhere.
 */
"use strict";

const { spawnSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");
const readline = require("readline");

const PLUGIN = "build-resume";
const MARKETPLACE = "build-resume-marketplace";
const PARTS = [".claude-plugin", "schemas", "scripts", "skills", "LICENSE", "README.md", "PRIVACY.md", "CHANGELOG.md"];
const SOURCE = path.resolve(__dirname, "..");
// Claude Code reads the plugin from here, so it must outlive npx's temporary folder.
const TARGET = path.join(os.homedir(), ".build-resume-plugin");

class InstallError extends Error {}

function claude(...args) {
  // On Windows, claude may be a .cmd file, which only starts through the shell. The arguments are
  // fixed names and TARGET, and a Windows path cannot contain a double quote.
  const options = { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] };
  const result = process.platform === "win32"
    ? spawnSync(`claude ${args.map(arg => `"${arg}"`).join(" ")}`, { ...options, shell: true })
    : spawnSync("claude", args, options);
  return { ok: result.status === 0, text: `${result.stdout || ""}${result.stderr || ""}`.trim() };
}

function checkClaude() {
  if (!claude("--version").ok) {
    throw new InstallError("Claude Code was not found. Install it from https://code.claude.com/docs/en/setup, open a new terminal and try again.");
  }
}

/** Turns what people paste or drag into a terminal into a full path. */
function toPath(text) {
  let value = text.trim().replace(/^& /, "").replace(/^(["'])(.*)\1$/, "$2");
  if (process.platform !== "win32") value = value.replace(/\\(.)/g, "$1");
  if (value === "~" || /^~[\\/]/.test(value)) value = path.join(os.homedir(), value.slice(1));
  return path.resolve(value);
}

/** Returns why the file cannot be used, or "" if it can. */
function resumeProblem(file) {
  if (path.extname(file).toLowerCase() !== ".docx") {
    return "Only Word files (.docx) work. Open the resume in Word and save it as Word Document (.docx).";
  }
  let data;
  try {
    data = fs.readFileSync(file);
  } catch (error) {
    return error.code === "ENOENT" ? "That file was not found." : "That file could not be read. If it is open in Word, close it and try again.";
  }
  return data.subarray(0, 2).toString() === "PK" ? "" : "That is not a valid Word file. Open it in Word and save it again as .docx.";
}

function makeAsker() {
  const reader = readline.createInterface({ input: process.stdin, terminal: false });
  const lines = reader[Symbol.asyncIterator]();
  const ask = async question => {
    process.stdout.write(question);
    const { value, done } = await lines.next();
    if (done) throw new InstallError("Stopped before an answer was given.");
    return value.trim();
  };
  ask.close = () => reader.close();
  return ask;
}

async function chooseResume(options, ask) {
  if (options.resume) {
    const file = toPath(options.resume);
    const problem = resumeProblem(file);
    if (problem) throw new InstallError(problem);
    return file;
  }
  if (!ask) return null;
  for (;;) {
    const answer = await ask("Path to your resume (.docx), or press Enter to add it later: ");
    if (!answer) return null;
    const file = toPath(answer);
    const problem = resumeProblem(file);
    if (!problem) return file;
    console.log(problem);
  }
}

async function chooseFolder(options, ask) {
  const usual = path.join(os.homedir(), "job-search");
  if (options.folder) return toPath(options.folder);
  const answer = ask ? await ask(`Folder for your job search files [${usual}]: `) : "";
  return answer ? toPath(answer) : usual;
}

async function copyResume(file, folder, ask) {
  const copy = path.join(folder, "resume", path.basename(file));
  if (fs.existsSync(copy) && !fs.readFileSync(copy).equals(fs.readFileSync(file))) {
    const answer = ask ? await ask("A different resume with this name is already there. Replace it? [y/N]: ") : "n";
    if (!/^y(es)?$/i.test(answer)) {
      console.log("Kept the resume that was already there.");
      return;
    }
  }
  fs.mkdirSync(path.dirname(copy), { recursive: true });
  if (path.resolve(file) !== copy) fs.copyFileSync(file, copy);
  console.log(`Copied your resume to ${copy}`);
}

/** Deletes TARGET, but only if it holds this plugin. */
function removeTarget() {
  if (!fs.existsSync(TARGET)) return;
  let name;
  try {
    name = JSON.parse(fs.readFileSync(path.join(TARGET, ".claude-plugin", "plugin.json"), "utf8")).name;
  } catch {
    // Not readable as this plugin: handled below.
  }
  if (name !== PLUGIN) throw new InstallError(`${TARGET} exists but does not hold this plugin. Move it away and try again.`);
  fs.rmSync(TARGET, { recursive: true, force: true });
}

function installPlugin() {
  removeTarget();
  for (const part of PARTS) {
    fs.cpSync(path.join(SOURCE, part), path.join(TARGET, part), {
      recursive: true,
      filter: name => path.basename(name) !== "__pycache__",
    });
  }
  for (const args of [["marketplace", "add", TARGET], ["install", `${PLUGIN}@${MARKETPLACE}`]]) {
    const result = claude("plugin", ...args);
    if (!result.ok) throw new InstallError(`Claude Code could not install the plugin:\n${result.text}`);
  }
}

async function install(options) {
  checkClaude();
  const ask = !options.resume && !options.yes ? makeAsker() : null;
  try {
    console.log("This installs the build-resume plugin for Claude Code. Your resume stays on this computer until you use it with Claude.\n");
    const resume = await chooseResume(options, ask);
    const folder = await chooseFolder(options, ask);
    fs.mkdirSync(folder, { recursive: true });
    if (resume) await copyResume(resume, folder, ask);
    installPlugin();
    console.log(`\nThe plugin is installed. To start:\n\n  cd "${folder}"\n  claude --chrome\n\nThen type /build-resume:start`);
  } finally {
    if (ask) ask.close();
  }
}

function uninstall() {
  checkClaude();
  const plugin = claude("plugin", "uninstall", `${PLUGIN}@${MARKETPLACE}`);
  const market = claude("plugin", "marketplace", "remove", MARKETPLACE);
  removeTarget();
  console.log(plugin.ok && market.ok ? "The plugin is removed." : "The plugin was already removed, or only partly installed. What was left is removed.");
  console.log("Your resume and job search files were not touched. Delete that folder yourself if you no longer need it.");
}

const HELP = `Usage:
  npx build-resume                              install, and ask for your resume
  npx build-resume --resume FILE --folder DIR   install without asking
  npx build-resume --yes                        install without a resume
  npx build-resume uninstall                    remove the plugin, keep your files`;

function parse(args) {
  const options = { command: "install" };
  for (let i = 0; i < args.length; i += 1) {
    const arg = args[i];
    if (arg === "--resume" || arg === "--folder") {
      i += 1;
      if (!args[i]) throw new InstallError(`${arg} needs a value.\n\n${HELP}`);
      options[arg.slice(2)] = args[i];
    } else if (arg === "--yes" || arg === "-y") options.yes = true;
    else if (arg === "--help" || arg === "-h") options.command = "help";
    else if (arg === "install" || arg === "uninstall") options.command = arg;
    else throw new InstallError(`Unknown option: ${arg}\n\n${HELP}`);
  }
  return options;
}

async function main() {
  const options = parse(process.argv.slice(2));
  if (options.command === "help") console.log(HELP);
  else if (options.command === "uninstall") uninstall();
  else await install(options);
}

main().catch(error => {
  // Other errors can hold personal paths, so only their code is shown.
  console.error(error instanceof InstallError ? error.message : `The installer failed (${error.code || error.name}).`);
  process.exitCode = 1;
});
