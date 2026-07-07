"""
Tool the agent calls to materialize its drafted content as a polished .docx.
This is the "tool orchestration" piece: the agent's plan ends with an explicit
"assemble into Word document" step, executed here via python-docx.
"""
import os
from datetime import datetime
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT

ACCENT_COLOR = RGBColor(0x1F, 0x4E, 0x79)  # dark blue


def _style_heading(paragraph, text, level):
    run = paragraph.add_run(text)
    paragraph.style = f"Heading {level}" if level > 0 else "Title"
    return run


def build_docx(plan: dict, draft: dict, output_dir: str = "outputs") -> str:
    os.makedirs(output_dir, exist_ok=True)
    doc = Document()

    # Title page block
    title_p = doc.add_paragraph()
    title_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_run = title_p.add_run(plan.get("title", "Generated Document"))
    title_run.font.size = Pt(26)
    title_run.font.bold = True
    title_run.font.color.rgb = ACCENT_COLOR

    subtitle_p = doc.add_paragraph()
    subtitle_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle_run = subtitle_p.add_run(
        f"{plan.get('doc_type', '').replace('_', ' ').title()}  |  "
        f"Generated {datetime.now().strftime('%d %b %Y')}"
    )
    subtitle_run.font.size = Pt(11)
    subtitle_run.font.italic = True
    subtitle_run.font.color.rgb = RGBColor(0x66, 0x66, 0x66)

    doc.add_paragraph()  # spacer

    # Assumptions box (transparency about agent's own decisions)
    assumptions = plan.get("assumptions", [])
    if assumptions:
        a_head = doc.add_paragraph()
        a_head_run = a_head.add_run("Agent Assumptions")
        a_head_run.font.bold = True
        a_head_run.font.size = Pt(11)
        a_head_run.font.color.rgb = ACCENT_COLOR
        for a in assumptions:
            bp = doc.add_paragraph(style="List Bullet")
            bp.add_run(a).italic = True
        doc.add_paragraph()

    doc.add_page_break()

    # Body sections
    for section in draft.get("sections", []):
        heading = section.get("heading", "Section")
        s_type = section.get("type", "paragraph")
        content = section.get("content", "")

        h = doc.add_heading(heading, level=1)
        for run in h.runs:
            run.font.color.rgb = ACCENT_COLOR

        if s_type == "bullets" and isinstance(content, list):
            for item in content:
                doc.add_paragraph(str(item), style="List Bullet")

        elif s_type == "table" and isinstance(content, dict):
            headers = content.get("headers", [])
            rows = content.get("rows", [])
            if headers:
                table = doc.add_table(rows=1, cols=len(headers))
                table.style = "Light Grid Accent 1"
                table.alignment = WD_TABLE_ALIGNMENT.CENTER
                hdr_cells = table.rows[0].cells
                for i, h_text in enumerate(headers):
                    hdr_cells[i].text = str(h_text)
                    for p in hdr_cells[i].paragraphs:
                        for r in p.runs:
                            r.font.bold = True
                for row in rows:
                    row_cells = table.add_row().cells
                    for i, val in enumerate(row):
                        if i < len(row_cells):
                            row_cells[i].text = str(val)
            doc.add_paragraph()

        else:  # paragraph fallback
            doc.add_paragraph(str(content))

        doc.add_paragraph()  # spacer between sections

    # Footer note
    footer_p = doc.add_paragraph()
    footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer_run = footer_p.add_run("— Generated autonomously by AI Agent —")
    footer_run.font.size = Pt(9)
    footer_run.font.color.rgb = RGBColor(0x99, 0x99, 0x99)

    safe_title = "".join(c if c.isalnum() or c in " -_" else "" for c in plan.get("title", "document"))
    filename = f"{safe_title.strip().replace(' ', '_')[:60]}.docx"
    filepath = os.path.join(output_dir, filename)
    doc.save(filepath)
    return filepath
