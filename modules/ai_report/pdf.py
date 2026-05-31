"""Build AI interview score report PDFs in memory (no disk persistence)."""
from __future__ import annotations

from io import BytesIO
from typing import Any, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .common import escape_multiline, fmt_num


def _wrap(text: Optional[str], max_len: int = 4000) -> str:
    return escape_multiline(text, max_len).replace("<br>\n", "<br/>")


def build_interview_report_pdf(
    *,
    application_id: str,
    interview_id: str,
    scores: dict[str, Any],
    candidate_name: Optional[str] = None,
    job_title: Optional[str] = None,
) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.75 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=18,
        spaceAfter=12,
        textColor=colors.HexColor("#1a1a2e"),
    )
    heading_style = ParagraphStyle(
        "SectionHeading",
        parent=styles["Heading2"],
        fontSize=13,
        spaceBefore=14,
        spaceAfter=8,
        textColor=colors.HexColor("#16213e"),
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontSize=10,
        leading=14,
    )

    story: list[Any] = []
    story.append(Paragraph("AI Interview Report", title_style))
    meta_lines = [
        f"<b>Application ID:</b> {application_id}",
        f"<b>Interview ID:</b> {interview_id}",
    ]
    if candidate_name:
        meta_lines.append(f"<b>Candidate:</b> {_wrap(candidate_name, 200)}")
    if job_title:
        meta_lines.append(f"<b>Job:</b> {_wrap(job_title, 200)}")
    story.append(Paragraph("<br/>".join(meta_lines), body_style))
    story.append(Spacer(1, 0.2 * inch))

    summary_rows = [
        ["Metric", "Value"],
        ["Weighted score (out of 90)", fmt_num(scores.get("total_weighted_score"))],
        ["Weighted %", f"{fmt_num(scores.get('weighted_percentage_out_of_90'))}%"],
        ["Communication score (avg / 10)", fmt_num(scores.get("communication_score"))],
        ["Communication %", f"{fmt_num(scores.get('communication_percentage_out_of_10'))}%"],
        ["Total % (out of 100)", f"{fmt_num(scores.get('total_percentage_out_of_100'))}%"],
    ]
    summary_table = Table(summary_rows, colWidths=[3.2 * inch, 3.0 * inch])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef5")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8f9fb")]),
            ]
        )
    )
    story.append(Paragraph("Summary", heading_style))
    story.append(summary_table)

    answers = scores.get("answers") or []
    story.append(Paragraph(f"Answers ({len(answers)})", heading_style))
    for idx, ans in enumerate(answers, start=1):
        q = ans.get("question") or f"Question {idx}"
        story.append(Paragraph(f"<b>Q{idx}.</b> {_wrap(q, 1500)}", body_style))
        detail = (
            f"Difficulty: {_wrap(ans.get('difficulty'), 50)} &nbsp;|&nbsp; "
            f"Score: {fmt_num(ans.get('answer_score'), 0)} &nbsp;|&nbsp; "
            f"Weighted: {fmt_num(ans.get('weighted_score'))} &nbsp;|&nbsp; "
            f"Communication: {fmt_num(ans.get('communication_score'))}"
        )
        story.append(Paragraph(detail, body_style))
        if ans.get("ai_remarks"):
            story.append(
                Paragraph(f"<i>AI remarks:</i> {_wrap(ans.get('ai_remarks'), 2000)}", body_style)
            )
        if ans.get("answer_transcription"):
            story.append(
                Paragraph(
                    f"<i>Transcript:</i> {_wrap(ans.get('answer_transcription'), 3000)}",
                    body_style,
                )
            )
        story.append(Spacer(1, 0.15 * inch))

    doc.build(story)
    return buffer.getvalue()
