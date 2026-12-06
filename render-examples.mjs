#!/usr/bin/env node
// Render every diagram of the SysML v2 official examples (SysML-v2-Release/sysml/src/examples)
// with the sysml-render CLI of a sysml-v2-render checkout.
//
//   node render-examples.mjs [--renderer <sysml-v2-render checkout>] [--format drawio,svg,png]
//
// The renderer defaults to $SYSML_RENDER_HOME, else ../sysml-v2-render next to this repo.
//
// Targets are the ones the renderer's reference-corpus run uses (renderer/oracle/corpus.mjs):
// a general view of each top-level package, each declared iv or gv view, and an interconnection
// view of each part (or part definition) that owns a connection, interface, flow or binding.
// The examples refer to each other across folders, so every example file is loaded on each run;
// the targets and outputs are grouped by the folder of the file that declares them:
// rendered/<example folder>/. Each folder's CLI output goes to rendered/<folder>/render.log and
// an overview to rendered/README.md.

import { readFileSync, writeFileSync, readdirSync, mkdirSync, rmSync, existsSync } from "node:fs";
import { join, dirname, relative, resolve } from "node:path";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const EXAMPLES = join(HERE, "SysML-v2-Release", "sysml", "src", "examples");
const OUT = join(HERE, "rendered");
const CONNECTORS = new Set(["connection", "interface", "flow", "binding"]);

const argv = process.argv.slice(2);
const opt = (name, fallback) => { const i = argv.indexOf(name); return i >= 0 ? argv[i + 1] : fallback; };
const rendererHome = resolve(opt("--renderer", process.env.SYSML_RENDER_HOME ?? join(HERE, "..", "sysml-v2-render")));
const formats = opt("--format", "drawio,svg,png");
const cli = join(rendererHome, "renderer", "bin", "sysml-render.js");
if (!existsSync(cli)) throw new Error(`no sysml-render CLI at ${cli}; pass --renderer <sysml-v2-render checkout>`);
if (!existsSync(EXAMPLES)) throw new Error(`no examples at ${EXAMPLES}; run: git submodule update --init`);

const { loadModel, listViews } = await import(join(rendererHome, "renderer", "src", "api.js"));

const files = readdirSync(EXAMPLES, { recursive: true })
  .filter((f) => f.endsWith(".sysml"))
  .map((f) => join(EXAMPLES, f))
  .sort();
const { model, errors } = loadModel(files.map((path) => ({ path, text: readFileSync(path, "utf8") })));
if (errors.length) console.error(`${errors.length} syntax errors while loading the examples (see the logs)`);

// target args per example folder, keyed by the folder relative to EXAMPLES
/** @type {Map<string, string[]>} */
const byFolder = new Map();
const seen = new Set();
const add = (flag, element) => {
  const file = element.loc?.file;
  if (!file) return;
  const qn = model.qualifiedName(element);
  if (seen.has(`${flag} ${qn}`)) return;
  seen.add(`${flag} ${qn}`);
  const folder = relative(EXAMPLES, dirname(file));
  byFolder.set(folder, [...(byFolder.get(folder) ?? []), flag, qn]);
};
for (const el of model.root.children) if (el.kind === "package") add("--gv", el);
for (const v of listViews(model)) if (v.rendering === "iv" || v.rendering === "gv") add("--view", v.element);
const walk = (el) => {
  if (el.kind === "part" && el.children.some((c) => CONNECTORS.has(c.kind))) add("--iv", el);
  for (const c of el.children) walk(c);
};
for (const el of model.root.children) walk(el);

const git = (cwd, ...a) => spawnSync("git", ["-C", cwd, ...a], { encoding: "utf8" }).stdout.trim();
const rendererVersion = JSON.parse(readFileSync(join(rendererHome, "renderer", "package.json"), "utf8")).version;
const rendererCommit = git(rendererHome, "rev-parse", "--short", "HEAD");
const rendererBranch = git(rendererHome, "rev-parse", "--abbrev-ref", "HEAD");
const examplesCommit = git(join(HERE, "SysML-v2-Release"), "rev-parse", "--short", "HEAD");
const examplesTag = git(join(HERE, "SysML-v2-Release"), "log", "-1", "--format=%s");

rmSync(OUT, { recursive: true, force: true });
const rows = [];
for (const folder of [...byFolder.keys()].sort()) {
  const out = join(OUT, folder);
  mkdirSync(out, { recursive: true });
  const r = spawnSync(process.execPath, [cli, ...files, ...byFolder.get(folder), "--out", out, "--format", formats, "--check", "--quiet"], { encoding: "utf8", maxBuffer: 64 << 20 });
  const log = `$ sysml-render <all ${files.length} example files> ${byFolder.get(folder).map((a) => (a.startsWith("--") ? a : JSON.stringify(a))).join(" ")} --out ${JSON.stringify(relative(HERE, out))} --format ${formats} --check --quiet\n\n${r.stdout}${r.stderr ? `\n--- stderr ---\n${r.stderr}` : ""}\nexit ${r.status}\n`;
  writeFileSync(join(out, "render.log"), log);
  const targets = byFolder.get(folder).length / 2;
  const rendered = r.stdout.split("\n").filter((l) => / top-level nodes, /.test(l)).length;
  const warnings = (r.stderr.match(/^warning: /gm) ?? []).length;
  rows.push({ folder, targets, rendered, exit: r.status, warnings });
  console.log(`${folder}: ${rendered}/${targets} rendered, exit ${r.status}`);
}

const total = rows.reduce((s, r) => ({ targets: s.targets + r.targets, rendered: s.rendered + r.rendered }), { targets: 0, rendered: 0 });
const md = [
  "# Rendered SysML v2 official examples",
  "",
  `- Examples: SysML-v2-Release \`${examplesCommit}\` (${examplesTag}), \`sysml/src/examples\`, ${files.length} files`,
  `- Renderer: sysml-v2-render ${rendererVersion} \`${rendererCommit}\` (${rendererBranch})`,
  `- Formats: ${formats}; every target rendered with \`--check\``,
  `- ${total.rendered} of ${total.targets} targets rendered`,
  "",
  "Exit 0: all rendered, layout clean. Exit 1: a target failed or a file had a syntax error. Exit 2: all rendered, but a layout check reported an error. Details in each folder's `render.log`.",
  "",
  "| Folder | Targets | Rendered | Exit | Warnings |",
  "| --- | ---: | ---: | ---: | ---: |",
  ...rows.map((r) => `| [${r.folder}](${encodeURI(r.folder)}/render.log) | ${r.targets} | ${r.rendered} | ${r.exit} | ${r.warnings} |`),
  "",
].join("\n");
writeFileSync(join(OUT, "README.md"), md);
console.log(`\n${total.rendered}/${total.targets} targets rendered → ${relative(HERE, OUT)}/`);
