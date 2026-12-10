"""Convertit RAPPORT_PROJET_NGINX.md en document Word professionnel.

Usage : python scripts/build_docx.py
Sortie : RAPPORT_PROJET_NGINX.docx
"""
import os
import re
import sys

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "RAPPORT_PROJET_NGINX.md")
OUT = os.path.join(ROOT, "RAPPORT_PROJET_NGINX.docx")

ACCENT = RGBColor(0xA8, 0x1C, 0x1C)
DARK = RGBColor(0x1A, 0x1A, 0x1A)
GREY = RGBColor(0x55, 0x55, 0x55)
CODE_BG = "F4F4F4"
CODE_FG = RGBColor(0x22, 0x22, 0x22)


# --------------------------------------------------------------------------
# Utilitaires
# --------------------------------------------------------------------------
def shade(paragraph, fill):
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    pPr.append(shd)


def cell_shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def add_page_number_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    fld1 = OxmlElement("w:fldChar")
    fld1.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld2 = OxmlElement("w:fldChar")
    fld2.set(qn("w:fldCharType"), "end")
    run._r.append(fld1)
    run._r.append(instr)
    run._r.append(fld2)
    run.font.size = Pt(9)
    run.font.color.rgb = GREY


def strip_links(text):
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)


INLINE_RE = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")


def add_inline(paragraph, text, size=None, color=None):
    text = strip_links(text)
    for part in INLINE_RE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            r = paragraph.add_run(part[2:-2])
            r.bold = True
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            r = paragraph.add_run(part[1:-1])
            r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
            r.font.size = Pt((size or 11) - 1.0)
            r.font.color.rgb = ACCENT
        else:
            r = paragraph.add_run(part)
        if size and not (part.startswith("`") and part.endswith("`")):
            r.font.size = Pt(size)
        if color is not None and not (part.startswith("`") and part.endswith("`")):
            r.font.color.rgb = color


# --------------------------------------------------------------------------
# Analyse du markdown
# --------------------------------------------------------------------------
def parse(md_text):
    lines = md_text.split("\n")
    blocks = []
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()

        # bloc de code
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            blocks.append(("code", lang, buf))
            continue

        # tableau
        if stripped.startswith("|"):
            rows = []
            while i < n and lines[i].strip().startswith("|"):
                raw = lines[i].strip()
                if not re.match(r"^\|[\s:\-|]+\|$", raw):
                    cells = [c.strip() for c in raw.strip("|").split("|")]
                    rows.append(cells)
                i += 1
            if rows:
                blocks.append(("table", rows))
            continue

        # titre
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            blocks.append(("heading", len(m.group(1)), m.group(2).strip()))
            i += 1
            continue

        # regle horizontale
        if re.match(r"^-{3,}$", stripped):
            blocks.append(("hr",))
            i += 1
            continue

        # citation / capture
        if stripped.startswith(">"):
            content = stripped.lstrip(">").strip()
            cap = re.match(r"^\*\*Capture\s*:\*\*\s*`([^`]+)`", content)
            if cap:
                blocks.append(("image", cap.group(1)))
            else:
                blocks.append(("quote", content))
            i += 1
            continue

        # liste a puces
        if re.match(r"^[-*]\s+", stripped):
            blocks.append(("bullet", re.sub(r"^[-*]\s+", "", stripped)))
            i += 1
            continue

        # liste numerotee
        if re.match(r"^\d+\.\s+", stripped):
            blocks.append(("number", re.sub(r"^\d+\.\s+", "", stripped)))
            i += 1
            continue

        if not stripped:
            i += 1
            continue

        blocks.append(("para", stripped))
        i += 1

    return blocks


# --------------------------------------------------------------------------
# Rendu
# --------------------------------------------------------------------------
def build_title_page(doc, blocks):
    """Rend les blocs precedant la premiere regle horizontale."""
    title = None
    subtitle = None
    meta = []
    for b in blocks:
        if b[0] == "heading" and b[1] == 1 and title is None:
            title = b[2]
        elif b[0] == "heading" and b[1] == 2 and subtitle is None:
            subtitle = b[2]
        elif b[0] == "para":
            meta.append(b[1])

    for _ in range(3):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(title or "Rapport")
    r.font.size = Pt(30)
    r.bold = True
    r.font.color.rgb = ACCENT
    r.font.name = "Calibri"

    if subtitle:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(subtitle)
        r.font.size = Pt(15)
        r.font.color.rgb = GREY
        r.italic = True

    # filet
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("_" * 46)
    r.font.color.rgb = ACCENT

    for _ in range(2):
        doc.add_paragraph()

    for line in meta:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(4)
        add_inline(p, line, size=11, color=DARK)

    for _ in range(3):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Rapport de realisation")
    r.font.size = Pt(11)
    r.font.color.rgb = GREY
    r.italic = True


def build_body(doc, blocks):
    for b in blocks:
        kind = b[0]

        if kind == "heading":
            level, text = b[1], b[2]
            if level == 1:
                p = doc.add_heading(level=1)
                r = p.add_run(text)
                r.font.size = Pt(20)
                r.font.color.rgb = ACCENT
                r.bold = True
            elif level == 2:
                p = doc.add_heading(level=2)
                r = p.add_run(text)
                r.font.size = Pt(15)
                r.font.color.rgb = ACCENT
                r.bold = True
            elif level == 3:
                p = doc.add_heading(level=3)
                r = p.add_run(text)
                r.font.size = Pt(12.5)
                r.font.color.rgb = DARK
                r.bold = True
            else:
                p = doc.add_heading(level=4)
                r = p.add_run(text)
                r.font.size = Pt(11.5)
                r.bold = True
                r.italic = True

        elif kind == "para":
            p = doc.add_paragraph()
            p.paragraph_format.space_after = Pt(8)
            p.paragraph_format.line_spacing = 1.15
            add_inline(p, b[1], size=11, color=DARK)

        elif kind == "bullet":
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(3)
            add_inline(p, b[1], size=11, color=DARK)

        elif kind == "number":
            p = doc.add_paragraph(style="List Number")
            p.paragraph_format.space_after = Pt(3)
            add_inline(p, b[1], size=11, color=DARK)

        elif kind == "quote":
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.8)
            p.paragraph_format.space_after = Pt(6)
            add_inline(p, b[1], size=10.5, color=GREY)

        elif kind == "code":
            lang, buf = b[1], b[2]
            if lang:
                cap = doc.add_paragraph()
                cap.paragraph_format.space_after = Pt(2)
                cap.paragraph_format.space_before = Pt(6)
                rc = cap.add_run(lang)
                rc.font.size = Pt(8)
                rc.font.color.rgb = GREY
                rc.italic = True
                rc.font.name = "Consolas"
            for line in buf:
                p = doc.add_paragraph()
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.left_indent = Cm(0.4)
                p.paragraph_format.line_spacing = 1.0
                shade(p, CODE_BG)
                r = p.add_run(line if line else " ")
                r.font.name = "Consolas"
                r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
                r.font.size = Pt(8.5)
                r.font.color.rgb = CODE_FG
            doc.add_paragraph().paragraph_format.space_after = Pt(2)

        elif kind == "table":
            rows = b[1]
            if not rows:
                continue
            ncols = max(len(r) for r in rows)
            table = doc.add_table(rows=0, cols=ncols)
            table.style = "Table Grid"
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for ri, row in enumerate(rows):
                cells = table.add_row().cells
                for ci in range(ncols):
                    txt = row[ci] if ci < len(row) else ""
                    cell = cells[ci]
                    cell.text = ""
                    p = cell.paragraphs[0]
                    p.paragraph_format.space_after = Pt(2)
                    p.paragraph_format.space_before = Pt(2)
                    add_inline(p, txt, size=9.5, color=DARK)
                    if ri == 0:
                        cell_shade(cell, "E8E8E8")
                        for r in p.runs:
                            r.bold = True
            doc.add_paragraph().paragraph_format.space_after = Pt(4)

        elif kind == "image":
            rel = b[1].replace("\\", "/")
            path = os.path.join(ROOT, rel)
            if os.path.exists(path):
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(2)
                p.add_run().add_picture(path, width=Cm(15.5))
                cap = doc.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.paragraph_format.space_after = Pt(10)
                rc = cap.add_run(os.path.basename(rel))
                rc.font.size = Pt(8.5)
                rc.italic = True
                rc.font.color.rgb = GREY

        elif kind == "hr":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(4)
            r = p.add_run("_" * 60)
            r.font.color.rgb = RGBColor(0xCC, 0xCC, 0xCC)


def main():
    if not os.path.exists(SRC):
        sys.exit("Source introuvable : " + SRC)

    with open(SRC, "r", encoding="utf-8") as f:
        md = f.read()

    blocks = parse(md)

    # separation page de titre / corps
    split_at = None
    for idx, b in enumerate(blocks):
        if b[0] == "hr":
            split_at = idx
            break
    head = blocks[:split_at] if split_at is not None else blocks[:6]
    body = blocks[split_at + 1:] if split_at is not None else blocks[6:]

    doc = Document()

    # styles de base
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")

    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.2)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    add_page_number_footer(section)

    build_title_page(doc, head)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    build_body(doc, body)

    doc.save(OUT)
    print("OK -> " + OUT)
    print("Taille : %.1f Ko" % (os.path.getsize(OUT) / 1024.0))


if __name__ == "__main__":
    main()
