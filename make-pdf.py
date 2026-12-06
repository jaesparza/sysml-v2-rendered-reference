#!/usr/bin/env python3
"""Collect every diagram in rendered/ into one vector PDF: rendered/sysml-v2-examples-diagrams.pdf.

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python make-pdf.py [--font-dir <folder with Arial TTFs>]

Run it after render-examples.mjs. The PDF opens with contents pages (linked to the diagrams) and
has one page per SVG, each page sized to its diagram, plus a bookmark outline by example folder.
A diagram whose layout check reported an error carries that error, from the folder's render.log,
in its page header.

The SVGs ask for "Helvetica, Arial, sans-serif"; they are drawn with Arial TrueType fonts (macOS
and Windows ship them), which, unlike the PDF base Helvetica, have the arrows (U+2190, U+2192) the
diagrams use.
"""

import argparse
import re
import sys
from pathlib import Path

from reportlab.lib.colors import Color, black
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.graphics import renderPDF
from svglib.fonts import register_font
from svglib.svglib import svg2rlg

HERE = Path(__file__).resolve().parent
RENDERED = HERE / "rendered"
PDF = RENDERED / "sysml-v2-examples-diagrams.pdf"
MARGIN = 24        # pt around each diagram
HEADER = 30        # pt for the title line above each diagram
ISSUE_LINE = 13    # pt per layout-check line in the header
MIN_WIDTH = 640    # pt, so the header fits on small diagrams
MAX_SIDE = 14400   # pt, the largest page side PDF viewers accept
A4 = (595.27, 841.89)
RED = Color(0.70, 0.15, 0.12)
GREY = Color(0.35, 0.35, 0.35)

FONT_DIRS = [Path("/System/Library/Fonts/Supplemental"), Path("/Library/Fonts"), Path("C:/Windows/Fonts")]
FACES = {  # (weight, style): file names to try
    ("normal", "normal"): ["Arial.ttf", "arial.ttf"],
    ("bold", "normal"): ["Arial Bold.ttf", "arialbd.ttf"],
    ("normal", "italic"): ["Arial Italic.ttf", "ariali.ttf"],
    ("bold", "italic"): ["Arial Bold Italic.ttf", "arialbi.ttf"],
}


def register_fonts(font_dirs):
    names = {}
    for (weight, style), files in FACES.items():
        path = next((d / f for d in font_dirs for f in files if (d / f).exists()), None)
        if path is None:
            sys.exit(f"no {' / '.join(files)} in {', '.join(map(str, font_dirs))}; pass --font-dir")
        name = f"ArialTT-{weight}-{style}"
        pdfmetrics.registerFont(TTFont(name, str(path)))
        register_font("Helvetica", str(path), weight, style, rlgFontName=name)
        names[(weight, style)] = name
    return names["normal", "normal"], names["bold", "normal"]


def read_index():
    """Folders in the order of rendered/README.md's table, and its metadata bullets."""
    readme = (RENDERED / "README.md").read_text(encoding="utf-8")
    folders = re.findall(r"^\| \[([^\]]+)\]", readme, re.M)
    meta = [line[2:].replace("`", "") for line in readme.splitlines() if line.startswith("- ")]
    return folders, meta


def collect(folders):
    sections = []
    n = 0
    for folder in folders:
        d = RENDERED / folder
        log = (d / "render.log").read_text(encoding="utf-8")
        diagrams = []
        for svg in sorted(d.glob("*.svg")):
            head = svg.read_text(encoding="utf-8")[:2000]
            m = re.search(r'<text[^>]*font-weight="bold"[^>]*>([^<]*)</text>', head)
            title = unescape(m.group(1)) if m else svg.stem
            issues = re.findall(rf"^error: {re.escape(svg.stem)}: (.*)$", log, re.M)
            n += 1
            diagrams.append({"key": f"d{n}", "n": n, "svg": svg, "base": svg.stem, "title": title, "issues": issues, "folder": folder})
        sections.append((folder, diagrams))
    return sections


def unescape(s):
    return s.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&#39;", "'").replace("&amp;", "&")


def fit(text, font, size, width):
    if stringWidth(text, font, size) <= width:
        return text
    while text and stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text + "…"


def contents(c, sections, meta, total, regular, bold):
    w, h = A4
    left, right, top, bottom = 46, w - 46, h - 52, 50
    y = top

    def newline(step):
        nonlocal y
        if y - step < bottom:
            c.showPage()
            c.setPageSize(A4)
            y = top
        y -= step

    c.setPageSize(A4)
    c.bookmarkPage("contents")
    c.addOutlineEntry("Contents", "contents", 0)
    c.setFont(bold, 18)
    newline(4)
    c.drawString(left, y, "SysML v2 official examples: rendered diagrams")
    newline(10)
    for line in meta:
        newline(14)
        c.setFont(regular, 9.5)
        c.setFillColor(GREY)
        c.drawString(left + 8, y, fit("• " + line, regular, 9.5, right - left - 8))
    newline(16)
    c.drawString(left, y, f"{total} diagrams, one page each, sized to the diagram; zoom in for detail. Entries link to their pages.")
    c.setFillColor(black)
    for folder, diagrams in sections:
        newline(22)
        c.setFont(bold, 11)
        c.drawString(left, y, folder)
        for d in diagrams:
            newline(13.5)
            c.setFont(regular, 9)
            num = f"{d['n']}."
            c.drawRightString(left + 22, y, num)
            note = f"  layout check: {len(d['issues'])} issue{'s' if len(d['issues']) > 1 else ''}" if d["issues"] else ""
            note_w = stringWidth(note, regular, 9)
            text = fit(d["title"], regular, 9, right - left - 28 - note_w)
            c.drawString(left + 28, y, text)
            if note:
                c.setFillColor(RED)
                c.drawString(left + 28 + stringWidth(text, regular, 9), y, note)
                c.setFillColor(black)
            c.linkRect("", d["key"], (left, y - 3, right, y + 10), relative=0, thickness=0)
    c.showPage()


def diagram_page(c, d, total, regular, bold):
    drawing = svg2rlg(str(d["svg"]))
    if drawing is None:
        sys.exit(f"cannot read {d['svg']}")
    header = HEADER + ISSUE_LINE * len(d["issues"])
    scale = min(1.0, (MAX_SIDE - 2 * MARGIN) / drawing.width, (MAX_SIDE - 2 * MARGIN - header) / drawing.height)
    dw, dh = drawing.width * scale, drawing.height * scale
    pw, ph = max(dw + 2 * MARGIN, MIN_WIDTH), dh + 2 * MARGIN + header
    c.setPageSize((pw, ph))
    c.bookmarkPage(d["key"])
    y = ph - MARGIN - 11
    c.setFont(bold, 11)
    lead = f"{d['n']}/{total}"
    c.drawString(MARGIN, y, lead)
    c.setFont(regular, 11)
    c.setFillColor(GREY)
    rest = f"   {d['folder']}  ·  {d['base']}" + ("" if scale == 1 else f"  ·  scaled to {scale:.0%}")
    c.drawString(MARGIN + stringWidth(lead, bold, 11), y, fit(rest, regular, 11, pw - 2 * MARGIN - stringWidth(lead, bold, 11)))
    c.setFillColor(RED)
    c.setFont(regular, 9.5)
    for issue in d["issues"]:
        y -= ISSUE_LINE
        c.drawString(MARGIN, y, fit(f"layout check: {issue}", regular, 9.5, pw - 2 * MARGIN))
    c.setFillColor(black)
    drawing.scale(scale, scale)
    renderPDF.draw(drawing, c, MARGIN, MARGIN)
    c.showPage()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--font-dir", action="append", type=Path, help="folder with the Arial TTFs (repeatable)")
    args = ap.parse_args()
    if not (RENDERED / "README.md").exists():
        sys.exit("no rendered/ output; run render-examples.mjs first")
    regular, bold = register_fonts(args.font_dir or FONT_DIRS)
    folders, meta = read_index()
    sections = collect(folders)
    total = sum(len(ds) for _, ds in sections)

    c = canvas.Canvas(str(PDF), pagesize=A4, pageCompression=1)
    c.setTitle("SysML v2 official examples: rendered diagrams")
    c.setCreator("sysml-v2-rendered-reference make-pdf.py")
    c.showOutline()
    contents(c, sections, meta, total, regular, bold)
    for folder, diagrams in sections:
        first = True
        for d in diagrams:
            diagram_page(c, d, total, regular, bold)
            if first:
                c.addOutlineEntry(folder, d["key"], 0, closed=1)
                first = False
            c.addOutlineEntry(d["title"], d["key"], 1)
    c.save()
    print(f"{total} diagrams → {PDF.relative_to(HERE)}")


if __name__ == "__main__":
    main()
