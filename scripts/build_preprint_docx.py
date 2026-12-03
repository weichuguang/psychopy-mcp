"""Convert preprint.md to a formatted DOCX without external converters.

This is intentionally a small, project-specific Markdown subset:
headings, paragraphs, bullets, tables, images and inline bold/italic.
Usage: python scripts/build_preprint_docx.py
"""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "preprint.md"
TARGET = ROOT / "preprint.docx"
CJK_FONT = "宋体"
HEAD_FONT = "黑体"


def set_run_font(run, size=None, bold=None, italic=None, east_asia=CJK_FONT, ascii_font="Times New Roman"):
    run.font.name = ascii_font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), east_asia)
    rfonts.set(qn("w:ascii"), ascii_font)
    rfonts.set(qn("w:hAnsi"), ascii_font)
    if size is not None:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if italic is not None:
        run.italic = italic


def add_inline(paragraph, text: str, size=11.5):
    text = text.replace("`", "")
    # links: [label](url) -> label (url)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", text)
    # split on ** for bold, then * for italic
    for bold_part in re.split(r"(\*\*.*?\*\*)", text):
        if not bold_part:
            continue
        is_bold = bold_part.startswith("**") and bold_part.endswith("**")
        body = bold_part[2:-2] if is_bold else bold_part
        for i, italic_part in enumerate(re.split(r"(\*[^*]+\*)", body)):
            if not italic_part:
                continue
            is_italic = i % 2 == 1
            run = paragraph.add_run(italic_part.strip("*") if is_italic else italic_part)
            set_run_font(run, size=size, bold=True if is_bold else None, italic=True if is_italic else None)


def add_paragraph(doc, text, style=None, size=11.5, align=None, first_line=None):
    p = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    if align is not None:
        p.alignment = align
    if first_line is not None:
        p.paragraph_format.first_line_indent = first_line
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.line_spacing = 1.35
    add_inline(p, text, size=size)
    return p


def add_table(doc, rows, size=8.5):
    if not rows:
        return
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for i, row in enumerate(rows):
        for j in range(cols):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            text = row[j] if j < len(row) else ""
            add_inline(p, text.replace("**", ""), size=size)
            if i == 0:
                for run in p.runs:
                    run.bold = True
    doc.add_paragraph()


def add_image(doc, alt, rel_path):
    path = (ROOT / rel_path).resolve()
    if not path.is_file():
        add_paragraph(doc, f"[missing image: {rel_path}]")
        return
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    run.add_picture(str(path), width=Inches(6.1))
    cap = doc.add_paragraph()
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_inline(cap, alt, size=9.5)
    for r in cap.runs:
        r.italic = True
    doc.add_paragraph()


def main() -> None:
    text = SOURCE.read_text(encoding="utf-8")
    lines = text.splitlines()
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Cm(2.4)
    section.bottom_margin = Cm(2.4)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(11.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), CJK_FONT)
    doc.core_properties.title = "PsychoPy-MCP 预印本"
    doc.core_properties.author = "魏楚光"

    i = 0
    in_references = False
    first_heading = True
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue
        if line.strip() == "---":
            i += 1
            continue
        if line.startswith("![") and "](" in line:
            m = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", line)
            if m:
                add_image(doc, m.group(1), m.group(2))
            i += 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                raw = lines[i].strip().strip("|")
                cells = [c.strip() for c in raw.split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                    rows.append(cells)
                i += 1
            add_table(doc, rows)
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            title = line[level:].strip()
            if level == 1 and first_heading:
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_after = Pt(8)
                run = p.add_run(title)
                set_run_font(run, size=18, bold=True, east_asia=HEAD_FONT, ascii_font=HEAD_FONT)
                first_heading = False
            else:
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(10 if level <= 2 else 6)
                p.paragraph_format.space_after = Pt(4)
                run = p.add_run(title)
                size = 15 if level == 2 else 13 if level == 3 else 12
                set_run_font(run, size=size, bold=True, east_asia=HEAD_FONT, ascii_font=HEAD_FONT)
            if title.strip() == "参考文献":
                in_references = True
            i += 1
            continue
        if line.startswith("- "):
            add_paragraph(doc, line[2:], style="List Bullet", size=11)
            i += 1
            continue
        m = re.match(r"^(\d+)\.\s+(.*)$", line)
        if m:
            add_paragraph(doc, m.group(2), style="List Number", size=11)
            i += 1
            continue
        # paragraph: collect until blank or structural line
        buf = [line]
        i += 1
        while i < len(lines):
            nxt = lines[i].rstrip()
            if not nxt.strip() or nxt.startswith("#") or nxt.startswith("|") or nxt.startswith("![") or nxt.startswith("- ") or re.match(r"^\d+\.\s+", nxt):
                break
            buf.append(nxt)
            i += 1
        para = " ".join(buf)
        # author/affiliation lines
        if para.startswith("（中国科学院心理研究所"):
            add_paragraph(doc, para, align=WD_ALIGN_PARAGRAPH.CENTER, size=10.5)
        elif para.startswith("（Institute of Psychology"):
            add_paragraph(doc, para, align=WD_ALIGN_PARAGRAPH.CENTER, size=10.5)
        elif para == "**魏楚光**" or para == "**Chuguang Wei**":
            p = add_paragraph(doc, para, align=WD_ALIGN_PARAGRAPH.CENTER, size=12)
        elif para.startswith("**摘要") or para.startswith("**Abstract") or para.startswith("**关键词") or para.startswith("**Keywords"):
            add_paragraph(doc, para, size=10.5, align=WD_ALIGN_PARAGRAPH.JUSTIFY, first_line=Cm(0.74))
        elif in_references:
            p = add_paragraph(doc, para, size=9.5)
            p.paragraph_format.left_indent = Cm(0.74)
            p.paragraph_format.first_line_indent = Cm(-0.74)
        else:
            add_paragraph(doc, para, align=WD_ALIGN_PARAGRAPH.JUSTIFY, first_line=Cm(0.74))
    doc.save(TARGET)
    print(f"wrote {TARGET}")


if __name__ == "__main__":
    main()
