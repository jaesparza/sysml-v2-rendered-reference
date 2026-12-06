# sysml-v2-rendered-reference

Diagrams of the SysML v2 official examples, rendered with
[sysml-v2-render](../sysml-v2-render).

- `SysML-v2-Release/`: git submodule of
  [Systems-Modeling/SysML-v2-Release](https://github.com/Systems-Modeling/SysML-v2-Release)
  (EPL-2.0), at the commit the renderer's reference corpus pins (2026-09.1).
- `render-examples.mjs`: renders every target of `sysml/src/examples` with the `sysml-render` CLI.
- `rendered/`: the output, one folder per example folder (drawio, svg, png and a `render.log`);
  [rendered/README.md](rendered/README.md) has the overview.
- `rendered/sysml-v2-examples-diagrams.pdf`: every diagram in one vector PDF (linked contents,
  bookmarks by folder, one page per diagram sized to it, layout-check errors in the page header),
  built by `make-pdf.py`.

Targets are those of the renderer's corpus run: a general view of each top-level package, each
declared iv/gv view, and an interconnection view of each part that owns a connector.

## Re-render

```sh
git submodule update --init --depth 1
node render-examples.mjs                              # renderer at ../sysml-v2-render
node render-examples.mjs --renderer /path/to/sysml-v2-render --format svg
```

The renderer checkout needs `npm ci` in its `renderer/` folder. `rendered/` is replaced on each run,
so rebuild the PDF afterwards:

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # once
.venv/bin/python make-pdf.py
```

The PDF uses the Arial TrueType fonts of macOS or Windows (`--font-dir` to point elsewhere).
