"""Build AI interview score report HTML in memory (no disk persistence)."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from .common import escape_multiline, escape_text, fmt_num


def _difficulty_badge(difficulty: Optional[str]) -> str:
    d = (difficulty or "").strip().lower()
    css = "badge"
    if d == "easy":
        css += " badge-easy"
        label = "Easy"
    elif d == "medium":
        css += " badge-medium"
        label = "Medium"
    elif d in ("hard", "difficult"):
        css += " badge-hard"
        label = "Hard"
    else:
        css += " badge-neutral"
        label = escape_text(difficulty) if difficulty else "—"
    return f'<span class="{css}">{label}</span>'


def _answer_rows(answers: list[dict[str, Any]]) -> str:
    if not answers:
        return (
            '<div class="empty-state">'
            "<p>No interview answers have been recorded for this session yet.</p>"
            "</div>"
        )
    blocks: list[str] = []
    for idx, ans in enumerate(answers, start=1):
        remarks = ""
        if ans.get("ai_remarks"):
            remarks = (
                '<div class="callout callout-ai">'
                "<h4>AI evaluation</h4>"
                f"<p>{escape_multiline(ans.get('ai_remarks'))}</p>"
                "</div>"
            )
        transcript = ""
        if ans.get("answer_transcription"):
            transcript = (
                '<div class="callout callout-transcript">'
                "<h4>Candidate response (transcript)</h4>"
                f"<p>{escape_multiline(ans.get('answer_transcription'))}</p>"
                "</div>"
            )
        blocks.append(
            f"""
            <article class="answer-card">
              <div class="answer-head">
                <span class="q-num">Q{idx:02d}</span>
                {_difficulty_badge(ans.get("difficulty"))}
              </div>
              <p class="question">{escape_multiline(ans.get("question"))}</p>
              <div class="score-pills">
                <div class="pill"><span>Answer score</span><strong>{fmt_num(ans.get("answer_score"), 0)}</strong></div>
                <div class="pill"><span>Weighted</span><strong>{fmt_num(ans.get("weighted_score"))}</strong></div>
                <div class="pill"><span>Communication</span><strong>{fmt_num(ans.get("communication_score"))}</strong></div>
              </div>
              {remarks}
              {transcript}
            </article>
            """
        )
    return "\n".join(blocks)


def build_interview_report_html(
    *,
    application_id: str,
    interview_id: str,
    scores: dict[str, Any],
    candidate_name: Optional[str] = None,
    job_title: Optional[str] = None,
    pdf_download_href: str = "?format=pdf",
) -> str:
    answers = scores.get("answers") or []
    generated_at = datetime.now(timezone.utc).strftime("%d %B %Y, %H:%M UTC")
    total_pct = fmt_num(scores.get("total_percentage_out_of_100"))
    candidate_display = escape_text(candidate_name) if candidate_name else "—"
    job_display = escape_text(job_title) if job_title else "—"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>AI Interview Assessment Report</title>
  <style>
    :root {{
      --navy: #0f172a;
      --navy-mid: #1e293b;
      --teal: #0d9488;
      --teal-light: #ccfbf1;
      --gold: #b45309;
      --bg: #f1f5f9;
      --card: #ffffff;
      --text: #0f172a;
      --text-soft: #475569;
      --border: #e2e8f0;
      --border-strong: #cbd5e1;
      --shadow: 0 4px 6px -1px rgba(15, 23, 42, 0.07), 0 2px 4px -2px rgba(15, 23, 42, 0.05);
      --radius: 12px;
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
      background: linear-gradient(160deg, #e2e8f0 0%, var(--bg) 40%, #f8fafc 100%);
      color: var(--text);
      line-height: 1.6;
      padding: 2rem 1rem 3rem;
      -webkit-font-smoothing: antialiased;
    }}
    .page {{ max-width: 920px; margin: 0 auto; }}

    .toolbar {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 1rem;
      margin-bottom: 1.25rem;
      padding: 0.85rem 1.25rem;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
    }}
    .toolbar-left {{ display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; }}
    .btn-download {{
      display: inline-flex;
      align-items: center;
      gap: 0.5rem;
      padding: 0.65rem 1.35rem;
      background: linear-gradient(135deg, var(--navy) 0%, var(--navy-mid) 100%);
      color: #fff !important;
      text-decoration: none;
      font-weight: 600;
      font-size: 0.875rem;
      letter-spacing: 0.02em;
      border-radius: 8px;
      transition: transform 0.15s, box-shadow 0.15s;
      box-shadow: 0 2px 8px rgba(15, 23, 42, 0.2);
    }}
    .btn-download:hover {{
      transform: translateY(-1px);
      box-shadow: 0 4px 12px rgba(15, 23, 42, 0.25);
    }}
    .btn-download svg {{ width: 18px; height: 18px; fill: currentColor; }}
    .toolbar-hint {{ font-size: 0.8125rem; color: var(--text-soft); }}

    .doc-header {{
      background: var(--card);
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      overflow: hidden;
      margin-bottom: 1.5rem;
      border: 1px solid var(--border);
    }}
    .doc-brand {{
      background: linear-gradient(120deg, var(--navy) 0%, #134e4a 55%, var(--teal) 100%);
      color: #fff;
      padding: 1.75rem 2rem;
      display: flex;
      flex-wrap: wrap;
      align-items: flex-end;
      justify-content: space-between;
      gap: 1rem;
    }}
    .brand-mark {{
      font-size: 0.7rem;
      font-weight: 700;
      letter-spacing: 0.2em;
      text-transform: uppercase;
      opacity: 0.85;
      margin-bottom: 0.35rem;
    }}
    .doc-title {{
      font-size: 1.65rem;
      font-weight: 700;
      letter-spacing: -0.02em;
      line-height: 1.2;
    }}
    .doc-subtitle {{
      font-size: 0.9rem;
      opacity: 0.9;
      margin-top: 0.35rem;
      font-weight: 400;
    }}
    .confidential {{
      font-size: 0.65rem;
      font-weight: 700;
      letter-spacing: 0.12em;
      text-transform: uppercase;
      padding: 0.4rem 0.75rem;
      border: 1px solid rgba(255,255,255,0.35);
      border-radius: 4px;
      background: rgba(0,0,0,0.15);
    }}
    .doc-meta {{
      padding: 1.5rem 2rem;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
      gap: 1.25rem 2rem;
      border-top: 1px solid var(--border);
    }}
    .meta-item label {{
      display: block;
      font-size: 0.6875rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--text-soft);
      margin-bottom: 0.25rem;
    }}
    .meta-item span {{
      font-size: 0.9375rem;
      font-weight: 600;
      color: var(--text);
      word-break: break-word;
    }}
    .meta-item span.mono {{
      font-family: ui-monospace, "Cascadia Code", monospace;
      font-size: 0.8125rem;
      font-weight: 500;
      color: var(--navy-mid);
    }}

    .hero-score {{
      display: grid;
      grid-template-columns: 1fr 2fr;
      gap: 1.25rem;
      margin-bottom: 1.5rem;
    }}
    @media (max-width: 640px) {{
      .hero-score {{ grid-template-columns: 1fr; }}
    }}
    .total-card {{
      background: linear-gradient(145deg, var(--navy) 0%, #115e59 100%);
      color: #fff;
      border-radius: var(--radius);
      padding: 1.75rem 1.5rem;
      text-align: center;
      box-shadow: var(--shadow);
      display: flex;
      flex-direction: column;
      justify-content: center;
      align-items: center;
    }}
    .total-card label {{
      font-size: 0.7rem;
      font-weight: 700;
      letter-spacing: 0.1em;
      text-transform: uppercase;
      opacity: 0.85;
    }}
    .total-card .value {{
      font-size: 3rem;
      font-weight: 800;
      line-height: 1.1;
      margin: 0.35rem 0 0.15rem;
      letter-spacing: -0.03em;
    }}
    .total-card .unit {{ font-size: 1.25rem; font-weight: 600; opacity: 0.9; }}
    .total-card .caption {{ font-size: 0.8rem; opacity: 0.75; margin-top: 0.5rem; }}

    .summary-grid {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 0.75rem;
    }}
    @media (max-width: 480px) {{
      .summary-grid {{ grid-template-columns: 1fr; }}
    }}
    .stat {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 1rem 1.15rem;
      box-shadow: 0 1px 2px rgba(15,23,42,0.04);
    }}
    .stat label {{
      display: block;
      font-size: 0.65rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      color: var(--text-soft);
      margin-bottom: 0.3rem;
    }}
    .stat strong {{
      font-size: 1.5rem;
      font-weight: 700;
      color: var(--navy);
      letter-spacing: -0.02em;
    }}
    .stat .suffix {{ font-size: 0.9rem; font-weight: 600; color: var(--text-soft); }}

    .section {{
      margin-bottom: 1.5rem;
    }}
    .section-head {{
      display: flex;
      align-items: center;
      gap: 0.75rem;
      margin-bottom: 1rem;
      padding-bottom: 0.65rem;
      border-bottom: 2px solid var(--navy);
    }}
    .section-head h2 {{
      font-size: 1.125rem;
      font-weight: 700;
      color: var(--navy);
      letter-spacing: -0.01em;
    }}
    .section-count {{
      font-size: 0.75rem;
      font-weight: 600;
      color: var(--teal);
      background: var(--teal-light);
      padding: 0.2rem 0.6rem;
      border-radius: 999px;
    }}

    .answer-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: var(--radius);
      padding: 1.35rem 1.5rem;
      margin-bottom: 1rem;
      box-shadow: var(--shadow);
    }}
    .answer-head {{
      display: flex;
      align-items: center;
      gap: 0.65rem;
      margin-bottom: 0.85rem;
    }}
    .q-num {{
      font-size: 0.75rem;
      font-weight: 800;
      color: var(--navy);
      background: #f1f5f9;
      border: 1px solid var(--border-strong);
      padding: 0.2rem 0.55rem;
      border-radius: 6px;
      letter-spacing: 0.05em;
    }}
    .badge {{
      font-size: 0.65rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      padding: 0.25rem 0.55rem;
      border-radius: 4px;
    }}
    .badge-easy {{ background: #dcfce7; color: #166534; }}
    .badge-medium {{ background: #fef3c7; color: #92400e; }}
    .badge-hard {{ background: #fee2e2; color: #991b1b; }}
    .badge-neutral {{ background: #f1f5f9; color: var(--text-soft); }}

    .question {{
      font-size: 1rem;
      font-weight: 600;
      color: var(--text);
      margin-bottom: 1rem;
      line-height: 1.55;
    }}
    .score-pills {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.65rem;
      margin-bottom: 1rem;
    }}
    .pill {{
      flex: 1;
      min-width: 100px;
      background: #f8fafc;
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 0.55rem 0.75rem;
      text-align: center;
    }}
    .pill span {{
      display: block;
      font-size: 0.625rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      color: var(--text-soft);
      margin-bottom: 0.15rem;
    }}
    .pill strong {{
      font-size: 1.125rem;
      color: var(--navy);
    }}
    .callout {{
      border-radius: 8px;
      padding: 0.85rem 1rem;
      margin-top: 0.75rem;
      font-size: 0.9rem;
    }}
    .callout h4 {{
      font-size: 0.65rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.06em;
      margin-bottom: 0.4rem;
    }}
    .callout p {{ margin: 0; color: var(--text-soft); line-height: 1.55; }}
    .callout-ai {{
      background: #eff6ff;
      border-left: 4px solid #3b82f6;
    }}
    .callout-ai h4 {{ color: #1d4ed8; }}
    .callout-transcript {{
      background: #f8fafc;
      border-left: 4px solid var(--border-strong);
    }}
    .callout-transcript h4 {{ color: var(--text-soft); }}

    .empty-state {{
      text-align: center;
      padding: 2.5rem;
      background: var(--card);
      border: 1px dashed var(--border-strong);
      border-radius: var(--radius);
      color: var(--text-soft);
    }}

    .doc-footer {{
      margin-top: 2rem;
      padding: 1.25rem 1.5rem;
      text-align: center;
      font-size: 0.75rem;
      color: var(--text-soft);
      border-top: 1px solid var(--border);
    }}
    .doc-footer strong {{ color: var(--navy); }}

    @media print {{
      body {{ background: white; padding: 0; }}
      .toolbar {{ display: none !important; }}
      .doc-header, .answer-card, .total-card, .stat {{ box-shadow: none; }}
      .answer-card {{ break-inside: avoid; page-break-inside: avoid; }}
    }}
  </style>
</head>
<body>
  <div class="page">
    <div class="toolbar">
      <div class="toolbar-left">
        <a class="btn-download" href="{escape_text(pdf_download_href)}">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m0 0l4-4m-4 4L8 11M4 17v2a2 2 0 002 2h12a2 2 0 002-2v-2"/></svg>
          Download PDF
        </a>
        <span class="toolbar-hint">Export a copy for your records</span>
      </div>
    </div>

    <header class="doc-header">
      <div class="doc-brand">
        <div>
          <div class="brand-mark">Must Hire</div>
          <h1 class="doc-title">AI Interview Assessment Report</h1>
          <p class="doc-subtitle">Automated evaluation summary &amp; response analysis</p>
        </div>
        <span class="confidential">Internal use</span>
      </div>
      <div class="doc-meta">
        <div class="meta-item">
          <label>Candidate</label>
          <span>{candidate_display}</span>
        </div>
        <div class="meta-item">
          <label>Position</label>
          <span>{job_display}</span>
        </div>

        <div class="meta-item">
          <label>Report generated</label>
          <span>{escape_text(generated_at)}</span>
        </div>
      </div>
    </header>

    <section class="hero-score" aria-label="Overall scores">
      <div class="total-card">
        <label>Overall score</label>
        <div class="value">{total_pct}<span class="unit">%</span></div>
        <p class="caption">Combined weighted &amp; communication</p>
      </div>
      <div class="summary-grid">
        <div class="stat">
          <label>Weighted score</label>
          <strong>{fmt_num(scores.get("total_weighted_score"))}<span class="suffix"> / 90</span></strong>
        </div>
        <div class="stat">
          <label>Weighted %</label>
          <strong>{fmt_num(scores.get("weighted_percentage_out_of_90"))}<span class="suffix">%</span></strong>
        </div>
        <div class="stat">
          <label>Communication</label>
          <strong>{fmt_num(scores.get("communication_score"))}<span class="suffix"> / 10</span></strong>
        </div>
        <div class="stat">
          <label>Communication %</label>
          <strong>{fmt_num(scores.get("communication_percentage_out_of_10"))}<span class="suffix">%</span></strong>
        </div>
      </div>
    </section>

    <section class="section" aria-label="Interview responses">
      <div class="section-head">
        <h2>Interview responses</h2>
        <span class="section-count">{len(answers)} question{"s" if len(answers) != 1 else ""}</span>
      </div>
      {_answer_rows(answers)}
    </section>

    <footer class="doc-footer">
      <p><strong>Must Hire</strong> · AI Interview Assessment · Generated {escape_text(generated_at)}</p>
      <p>This document is confidential and intended for authorized hiring personnel only.</p>
    </footer>
  </div>
</body>
</html>
"""
