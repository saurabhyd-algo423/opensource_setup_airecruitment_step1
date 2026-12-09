"""
resume_screening_pdf.py
-----------------------
Generates a per-candidate PDF screening report from the batch JSON produced
by batch_processor.py / the ATS engine.

Usage (standalone):
    python resume_screening_pdf.py --batch results.json --out ./reports

Usage (import):
    from resume_screening_pdf import generate_screening_reports
    paths = generate_screening_reports(batch_data, output_dir="./reports")
"""

import os
import json
import argparse
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from reportlab.lib.pagesizes import A4 # type: ignore
from reportlab.lib import colors # type: ignore
from reportlab.lib.units import mm # type: ignore
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT # type: ignore
from reportlab.lib.styles import ParagraphStyle # type: ignore
from reportlab.platypus import ( # type: ignore
    SimpleDocTemplate, Paragraph, Spacer, Table, Flowable,
)

# ---------------------------------------------------------------------------
# PALETTE
# ---------------------------------------------------------------------------
_DARK_NAVY   = colors.HexColor("#0D1B2A")
_ACCENT_BLUE = colors.HexColor("#1B6CA8")
_LIGHT_BLUE  = colors.HexColor("#E8F4FD")
_SUCCESS     = colors.HexColor("#27AE60")
_WARNING     = colors.HexColor("#E67E22")
_DANGER      = colors.HexColor("#C0392B")
_NEUTRAL     = colors.HexColor("#7F8C8D")
_LIGHT_GRAY  = colors.HexColor("#F5F6FA")
_MID_GRAY    = colors.HexColor("#BDC3C7")
_TEXT_DARK   = colors.HexColor("#2C3E50")
_WHITE       = colors.white
_TEAL        = colors.HexColor("#117A8B")
_GOLD_RING   = colors.HexColor("#F1C40F")
_SILVER_RING = colors.HexColor("#95A5A6")
_BRONZE_RING = colors.HexColor("#CA6F1E")

PAGE_W, PAGE_H = A4
MARGIN    = 18 * mm
CONTENT_W = PAGE_W - 2 * MARGIN


# ---------------------------------------------------------------------------
# FLOWABLES
# ---------------------------------------------------------------------------
class _ScoreBar(Flowable):
    def __init__(self, score: float, width: float = 300, height: float = 10):
        super().__init__()
        self.score  = score
        self.width  = width
        self.height = height

    def wrap(self, aW, aH):
        return self.width, self.height

    def draw(self):
        self.canv.setFillColor(_MID_GRAY)
        self.canv.roundRect(0, 0, self.width, self.height, 4, fill=1, stroke=0)
        bar_color = _SUCCESS if self.score >= 75 else (_WARNING if self.score >= 55 else _DANGER)
        self.canv.setFillColor(bar_color)
        fill_w = max((self.score / 100) * self.width, 0)
        self.canv.roundRect(0, 0, fill_w, self.height, 4, fill=1, stroke=0)


class _SectionHeader(Flowable):
    def __init__(self, text: str, doc_width: float, bg=None, fg=None):
        super().__init__()
        self.text      = text
        self.doc_width = doc_width
        self.bg        = bg or _ACCENT_BLUE
        self.fg        = fg or _WHITE
        self.height    = 24

    def wrap(self, aW, aH):
        return self.doc_width, self.height

    def draw(self):
        self.canv.setFillColor(self.bg)
        self.canv.roundRect(0, 0, self.doc_width, self.height, 5, fill=1, stroke=0)
        self.canv.setFillColor(self.fg)
        self.canv.setFont("Helvetica-Bold", 10)
        self.canv.drawString(10, 7, self.text.upper())


class _RankBadge(Flowable):
    """Circular rank badge."""
    def __init__(self, rank: int, total: int, size: float = 54):
        super().__init__()
        self.rank  = rank
        self.total = total
        self.size  = size

    def wrap(self, aW, aH):
        return self.size, self.size

    def draw(self):
        cx = self.size / 2
        cy = self.size / 2
        r  = self.size / 2 - 2

        if self.rank == 1:
            ring, bg = _GOLD_RING,   colors.HexColor("#FEF9E7")
        elif self.rank == 2:
            ring, bg = _SILVER_RING, colors.HexColor("#F2F3F4")
        elif self.rank == 3:
            ring, bg = _BRONZE_RING, colors.HexColor("#FDFEFE")
        else:
            ring, bg = _ACCENT_BLUE, _LIGHT_BLUE

        self.canv.setFillColor(ring)
        self.canv.circle(cx, cy, r, fill=1, stroke=0)
        self.canv.setFillColor(bg)
        self.canv.circle(cx, cy, r - 3, fill=1, stroke=0)

        self.canv.setFillColor(ring)
        self.canv.setFont("Helvetica-Bold", 17 if self.rank < 10 else 13)
        self.canv.drawCentredString(cx, cy + 3, f"#{self.rank}")
        self.canv.setFont("Helvetica", 7)
        self.canv.setFillColor(_NEUTRAL)
        self.canv.drawCentredString(cx, cy - 10, f"of {self.total}")


# ---------------------------------------------------------------------------
# STYLES
# ---------------------------------------------------------------------------
def _styles() -> Dict[str, ParagraphStyle]:
    return {
        "normal":    ParagraphStyle("normal",    fontName="Helvetica",      fontSize=9,   leading=14, textColor=_TEXT_DARK),
        "bold":      ParagraphStyle("bold",      fontName="Helvetica-Bold", fontSize=9,   leading=14, textColor=_TEXT_DARK),
        "small":     ParagraphStyle("small",     fontName="Helvetica",      fontSize=8,   leading=12, textColor=_NEUTRAL),
        "bullet":    ParagraphStyle("bullet",    fontName="Helvetica",      fontSize=8.5, leading=14, leftIndent=10, textColor=_TEXT_DARK),
        "narrative": ParagraphStyle("narrative", fontName="Helvetica",      fontSize=9,   leading=15, textColor=_TEXT_DARK, spaceAfter=4),
        "tag_white": ParagraphStyle("tag_white", fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=_WHITE,   alignment=TA_CENTER),
        "tag_red":   ParagraphStyle("tag_red",   fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=_DANGER,  alignment=TA_CENTER),
        "tag_gray":  ParagraphStyle("tag_gray",  fontName="Helvetica-Bold", fontSize=7.5, leading=10, textColor=_NEUTRAL, alignment=TA_CENTER),
    }


def _hex_score(s: float) -> str:
    return "#27AE60" if s >= 75 else ("#E67E22" if s >= 55 else "#C0392B")


def _recommendation(score: float) -> Tuple[str, Any]:
    if score >= 80:   return "STRONG SHORTLIST",    _SUCCESS
    if score >= 65:   return "SHORTLIST",            _ACCENT_BLUE
    if score >= 50:   return "CONSIDER WITH REVIEW", _WARNING
    return "NOT RECOMMENDED", _DANGER


# ---------------------------------------------------------------------------
# CARD BUILDERS
# ---------------------------------------------------------------------------
def _score_card(label: str, score: float, width: float) -> Table:
    c = _hex_score(score)
    return Table([[Paragraph(
        f'<font color="#7F8C8D" size="7">{label}</font><br/>'
        f'<font color="{c}" size="15"><b>{score:.1f}</b></font>'
        f'<font color="#7F8C8D" size="8">/100</font>',
        ParagraphStyle("crd", fontName="Helvetica", fontSize=9, leading=15, alignment=TA_CENTER)
    )]], colWidths=[width], style=[
        ("BACKGROUND",    (0,0),(-1,-1), _LIGHT_GRAY),
        ("BOX",           (0,0),(-1,-1), 0.5, _MID_GRAY),
        ("TOPPADDING",    (0,0),(-1,-1), 10),
        ("BOTTOMPADDING", (0,0),(-1,-1), 10),
        ("ALIGN",         (0,0),(-1,-1), "CENTER"),
    ])


def _info_card(label: str, value: str, width: float) -> Table:
    return Table([[Paragraph(
        f'<font color="#7F8C8D" size="7">{label}</font><br/>'
        f'<font color="#1B6CA8" size="12"><b>{value}</b></font>',
        ParagraphStyle("icrd", fontName="Helvetica", fontSize=9, leading=13, alignment=TA_CENTER)
    )]], colWidths=[width], style=[
        ("BACKGROUND",    (0,0),(-1,-1), _LIGHT_BLUE),
        ("BOX",           (0,0),(-1,-1), 0.5, _ACCENT_BLUE),
        ("TOPPADDING",    (0,0),(-1,-1), 8),
        ("BOTTOMPADDING", (0,0),(-1,-1), 8),
        ("ALIGN",         (0,0),(-1,-1), "CENTER"),
    ])


# ---------------------------------------------------------------------------
# SCORE BREAKDOWN TABLE
# ---------------------------------------------------------------------------
def _score_breakdown_table(breakdown: Dict[str, Any], content_w: float) -> Table:
    DIMENSIONS = [
        ("skills_match",     "Skills Match"),
        ("domain_match",     "Domain Match"),
        ("experience_match", "Experience Match"),
        ("title_match",      "Title Match"),
        ("education_match",  "Education Match"),
        ("recency_score",    "Recency Score"),
        ("structure_score",  "Resume Structure"),
    ]
    NAME_W  = content_w * 0.28
    BAR_W   = content_w * 0.50
    SCORE_W = content_w * 0.11
    BADGE_W = content_w * 0.11

    valid = [(k, l) for k, l in DIMENSIONS if breakdown.get(k) is not None]
    rows  = []
    for key, label in valid:
        score = float(breakdown[key])
        c     = _hex_score(score)
        badge = "HIGH" if score >= 75 else ("MED" if score >= 55 else "LOW")
        rows.append([
            Paragraph(label, ParagraphStyle("dn", fontName="Helvetica", fontSize=8.5, leading=12, textColor=_TEXT_DARK)),
            _ScoreBar(score, width=BAR_W - 10, height=9),
            Paragraph(f'<font color="{c}"><b>{score:.0f}</b></font>',
                      ParagraphStyle("ds", fontName="Helvetica-Bold", fontSize=9, leading=12, alignment=TA_CENTER)),
            Paragraph(f'<font color="#FFFFFF"><b>{badge}</b></font>',
                      ParagraphStyle("db", fontName="Helvetica-Bold", fontSize=7, leading=10, alignment=TA_CENTER, textColor=_WHITE)),
        ])

    if not rows:
        return Table([[Paragraph("No breakdown data", ParagraphStyle("nb", fontName="Helvetica", fontSize=9))]],
                     colWidths=[content_w])

    tstyle = [
        ("VALIGN",         (0,0),(-1,-1), "MIDDLE"),
        ("TOPPADDING",     (0,0),(-1,-1), 5),
        ("BOTTOMPADDING",  (0,0),(-1,-1), 5),
        ("LEFTPADDING",    (0,0),(0,-1),  8),
        ("RIGHTPADDING",   (0,0),(-1,-1), 4),
        ("LINEBELOW",      (0,0),(-1,-2), 0.3, _MID_GRAY),
        ("ROWBACKGROUNDS", (0,0),(-1,-1), [_WHITE, _LIGHT_GRAY]),
    ]
    for i, (key, _) in enumerate(valid):
        score = float(breakdown[key])
        bg = (colors.HexColor("#EAF9EF") if score >= 75
              else colors.HexColor("#FEF9E7") if score >= 55
              else colors.HexColor("#FDEDEC"))
        tstyle.append(("BACKGROUND", (3, i), (3, i), bg))

    return Table(rows, colWidths=[NAME_W, BAR_W, SCORE_W, BADGE_W], style=tstyle)


# ---------------------------------------------------------------------------
# PILL GRID HELPERS
# ---------------------------------------------------------------------------
def _build_pill_grid(
    skills:       List[str],
    content_w:    float,
    S:            dict,
    pill_w:       float,
    fill_fn,           # callable(sk_lower) -> (bg_color, text_style_key, border_color|None)
) -> Table:
    """Generic pill grid. fill_fn decides colour per skill."""
    if not skills:
        return Table([[Paragraph("None", S["small"])]], colWidths=[content_w])

    cols  = max(1, int(content_w / pill_w))
    col_w = content_w / cols
    rows  = []
    tstyle = [
        ("ALIGN",         (0,0),(-1,-1), "CENTER"),
        ("TOPPADDING",    (0,0),(-1,-1), 5),
        ("BOTTOMPADDING", (0,0),(-1,-1), 5),
        ("LEFTPADDING",   (0,0),(-1,-1), 3),
        ("RIGHTPADDING",  (0,0),(-1,-1), 3),
    ]
    r = 0
    for i in range(0, len(skills), cols):
        chunk = skills[i:i + cols]
        while len(chunk) < cols:
            chunk.append("")
        row = []
        for c, sk in enumerate(chunk):
            if not sk:
                row.append("")
                continue
            bg, ts_key, border = fill_fn(sk.lower())
            row.append(Paragraph(f'<b>{sk.upper()}</b>', S[ts_key]))
            if bg:
                tstyle.append(("BACKGROUND", (c, r), (c, r), bg))
            if border:
                tstyle.append(("BOX", (c, r), (c, r), 0.7, border))
        rows.append(row)
        r += 1

    return Table(rows, colWidths=[col_w] * cols, style=tstyle)


def _jd_core_pill_grid(
    jd_core:     List[str],
    matched_set: set,
    content_w:   float,
    S:           dict,
) -> Table:
    def fill(sk):
        if sk in matched_set:
            return _SUCCESS, "tag_white", None
        return colors.HexColor("#FDEDEC"), "tag_red", _DANGER
    return _build_pill_grid(jd_core, content_w, S, 100, fill)


def _jd_secondary_pill_grid(
    jd_sec:         List[str],
    matched_nice_set: set,
    content_w:      float,
    S:              dict,
) -> Table:
    def fill(sk):
        if sk in matched_nice_set:
            return _TEAL, "tag_white", None
        return _LIGHT_GRAY, "tag_gray", _MID_GRAY
    return _build_pill_grid(jd_sec, content_w, S, 100, fill)


def _candidate_skill_grid(
    all_skills:       List[str],
    matched_req_set:  set,
    matched_nice_set: set,
    content_w:        float,
    S:                dict,
) -> Table:
    def fill(sk):
        if sk in matched_req_set:
            return _ACCENT_BLUE, "tag_white", None
        if sk in matched_nice_set:
            return _TEAL, "tag_white", None
        return _LIGHT_GRAY, "tag_gray", _MID_GRAY
    return _build_pill_grid(all_skills, content_w, S, 90, fill)


# ---------------------------------------------------------------------------
# COLOUR LEGEND
# ---------------------------------------------------------------------------
def _colour_legend(content_w: float, show_nice: bool) -> Table:
    items = [
        (_SUCCESS,                  _WHITE,   "Core skill — Matched"),
        (colors.HexColor("#FDEDEC"), _DANGER, "Core skill — Missing"),
    ]
    if show_nice:
        items += [
            (_TEAL,      _WHITE,   "Secondary — Matched"),
            (_LIGHT_GRAY, _NEUTRAL, "Secondary — Not present"),
        ]

    cells = []
    for bg, fg, label in items:
        swatch = Table([[""]], colWidths=[14], rowHeights=[10], style=[
            ("BACKGROUND", (0,0),(-1,-1), bg),
            ("BOX",        (0,0),(-1,-1), 0.5, _MID_GRAY if bg == _LIGHT_GRAY else bg),
            ("TOPPADDING", (0,0),(-1,-1), 0),
            ("BOTTOMPADDING", (0,0),(-1,-1), 0),
        ])
        lbl = Paragraph(label, ParagraphStyle("ll", fontName="Helvetica", fontSize=7.5,
                                               leading=10, textColor=_NEUTRAL))
        cells.append(Table([[swatch, lbl]], colWidths=[18, 95],
                            style=[("VALIGN",(0,0),(-1,-1),"MIDDLE"),
                                   ("LEFTPADDING",(0,0),(-1,-1),0),
                                   ("RIGHTPADDING",(0,0),(-1,-1),4)]))

    col_w = content_w / len(cells)
    return Table([cells], colWidths=[col_w] * len(cells), style=[
        ("TOPPADDING",    (0,0),(-1,-1), 5),
        ("BOTTOMPADDING", (0,0),(-1,-1), 5),
        ("BACKGROUND",    (0,0),(-1,-1), _LIGHT_GRAY),
        ("BOX",           (0,0),(-1,-1), 0.4, _MID_GRAY),
    ])


# ---------------------------------------------------------------------------
# SUB-SECTION LABEL BAR  (lighter than SectionHeader)
# ---------------------------------------------------------------------------
def _sub_label(left_text: str, right_text: str, content_w: float) -> Table:
    return Table([[
        Paragraph(left_text,  ParagraphStyle("sl",  fontName="Helvetica-Bold", fontSize=9,   leading=12, textColor=_TEXT_DARK)),
        Paragraph(right_text, ParagraphStyle("slr", fontName="Helvetica",      fontSize=8.5, leading=12, textColor=_NEUTRAL, alignment=TA_RIGHT)),
    ]], colWidths=[content_w * 0.6, content_w * 0.4], style=[
        ("BACKGROUND",    (0,0),(-1,-1), _LIGHT_GRAY),
        ("BOX",           (0,0),(-1,-1), 0.4, _MID_GRAY),
        ("LEFTPADDING",   (0,0),(-1,-1), 10),
        ("RIGHTPADDING",  (0,0),(-1,-1), 10),
        ("TOPPADDING",    (0,0),(-1,-1), 6),
        ("BOTTOMPADDING", (0,0),(-1,-1), 6),
    ])


# ---------------------------------------------------------------------------
# MAIN PDF BUILDER
# ---------------------------------------------------------------------------
def build_candidate_pdf(
    candidate_data:   Dict[str, Any],
    jd_info:          Optional[Dict[str, Any]],
    output_path:      str,
    batch_name:       str = "",
    batch_timestamp:  str = "",
    rank:             int = 0,
    total_candidates: int = 0,
) -> str:

    doc = SimpleDocTemplate(
        output_path, pagesize=A4,
        leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=MARGIN,  bottomMargin=MARGIN,
    )
    S     = _styles()
    story = []

    # ── Unpack ───────────────────────────────────────────────────────────────
    raw_name     = candidate_data.get("candidate", "Unknown")
    display_name = os.path.splitext(raw_name)[0].replace("_", " ")

    score          = float(candidate_data.get("score", 0))
    breakdown      = candidate_data.get("score_breakdown", {})
    fit_summary    = breakdown.get("resume_fit_summary", {})
    skills_analysis= candidate_data.get("skills_analysis", {})
    experience     = candidate_data.get("experience", 0)
    all_skills     = candidate_data.get("skills", [])
    token_usage    = candidate_data.get("token_usage", {})
    resume_insight = candidate_data.get("resume_insight", "")
    parsing_method = candidate_data.get("parsing_method", "N/A").upper()

    overall_fit   = fit_summary.get("overall_fit", "")
    key_strengths = fit_summary.get("key_strengths", [])
    gaps          = fit_summary.get("gaps_or_concerns", [])

    matched_req  = skills_analysis.get("matched_required_skills", [])
    missing_req  = skills_analysis.get("missing_required_skills", [])
    matched_nice = skills_analysis.get("matched_nice_to_have_skills", [])
    req_total    = skills_analysis.get("jd_required_skills_total", 0)
    nice_total   = skills_analysis.get("jd_nice_to_have_total", 0)
    req_matched  = skills_analysis.get("matched_required_skills_count", 0)

    # JD structured data
    jd_struct    = {}
    if jd_info:
        jd_struct = jd_info.get("structured", jd_info) if isinstance(jd_info, dict) else {}
    job_title      = jd_struct.get("title", "N/A")
    req_exp        = jd_struct.get("required_years_experience", "N/A")
    seniority      = str(jd_struct.get("seniority", "N/A")).upper()
    jd_core_skills = jd_struct.get("required_skills", [])
    jd_sec_skills  = jd_struct.get("nice_to_have_skills", [])

    matched_req_set  = {s.lower() for s in matched_req}
    matched_nice_set = {s.lower() for s in matched_nice}
    date_str = batch_timestamp[:10] if batch_timestamp else datetime.now().strftime("%Y-%m-%d")

    # ═══════════════════════════════════════════════════════════════════════
    # HEADER BANNER
    # ═══════════════════════════════════════════════════════════════════════
    story.append(Table([[
        Paragraph('<font color="#FFFFFF"><b>RESUME SCREENING REPORT</b></font>',
                  ParagraphStyle("ht", fontName="Helvetica-Bold", fontSize=15, textColor=_WHITE, leading=19)),
        Paragraph(
            f'<font color="#BDC3C7">Batch: {batch_name}</font><br/>'
            f'<font color="#BDC3C7">Date: {date_str}  |  Role: {job_title}</font><br/>'
            f'<font color="#BDC3C7">Parser: {parsing_method}  |  Seniority: {seniority}</font>',
            ParagraphStyle("hm", fontName="Helvetica", fontSize=8.5, textColor=_WHITE, leading=13, alignment=TA_RIGHT)),
    ]], colWidths=[CONTENT_W * 0.5, CONTENT_W * 0.5], style=[
        ("BACKGROUND",    (0,0),(-1,-1), _DARK_NAVY),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LEFTPADDING",   (0,0),(-1,-1), 14), ("RIGHTPADDING",  (0,0),(-1,-1), 14),
        ("TOPPADDING",    (0,0),(-1,-1), 14), ("BOTTOMPADDING", (0,0),(-1,-1), 14),
    ]))
    story.append(Spacer(1, 8))

    # ═══════════════════════════════════════════════════════════════════════
    # CANDIDATE NAME BAR  +  RANK BADGE
    # ═══════════════════════════════════════════════════════════════════════
    name_p = Paragraph(
        f'<font color="#1B6CA8"><b>{display_name}</b></font>',
        ParagraphStyle("cn", fontName="Helvetica-Bold", fontSize=13, textColor=_ACCENT_BLUE, leading=16))
    meta_p = Paragraph(
        f'<font color="#7F8C8D">Experience: </font><font color="#2C3E50"><b>{experience:.1f} yrs</b></font><br/>'
        f'<font color="#7F8C8D">Required: </font><font color="#2C3E50"><b>{req_exp} yrs</b></font>'
        f'<font color="#7F8C8D">  |  Seniority: </font><font color="#2C3E50"><b>{seniority}</b></font>',
        ParagraphStyle("cm", fontName="Helvetica", fontSize=8.5, textColor=_NEUTRAL, leading=13, alignment=TA_RIGHT))

    if rank > 0 and total_candidates > 0:
        name_row  = [[name_p, meta_p, _RankBadge(rank, total_candidates, size=54)]]
        col_widths = [CONTENT_W * 0.50, CONTENT_W * 0.35, CONTENT_W * 0.15]
    else:
        name_row  = [[name_p, meta_p]]
        col_widths = [CONTENT_W * 0.55, CONTENT_W * 0.45]

    story.append(Table(name_row, colWidths=col_widths, style=[
        ("BACKGROUND",    (0,0),(-1,-1), _LIGHT_BLUE),
        ("BOX",           (0,0),(-1,-1), 0.5, _ACCENT_BLUE),
        ("VALIGN",        (0,0),(-1,-1), "MIDDLE"),
        ("LEFTPADDING",   (0,0),(-1,-1), 12), ("RIGHTPADDING",  (0,0),(-1,-1), 12),
        ("TOPPADDING",    (0,0),(-1,-1), 10), ("BOTTOMPADDING", (0,0),(-1,-1), 10),
    ]))
    story.append(Spacer(1, 10))

    # ═══════════════════════════════════════════════════════════════════════
    # SCORE CARDS
    # ═══════════════════════════════════════════════════════════════════════
    cw = (CONTENT_W - 16) / 5
    story.append(Table([[
    _score_card("OVERALL SCORE",  score,                                cw),
    _score_card("SKILLS MATCH",   breakdown.get("skills_match", 0),    cw),
    _score_card("EXP. MATCH",     breakdown.get("experience_match", 0),cw),
    _info_card("CORE SKILLS",     f"{req_matched}/{req_total}",         cw),
    ]], colWidths=[cw] * 4, style=[
        ("LEFTPADDING",  (0,0),(-1,-1), 4),
        ("RIGHTPADDING", (0,0),(-1,-1), 4),
    ]))
    story.append(Spacer(1, 12))

    # ═══════════════════════════════════════════════════════════════════════
    # SCORE BREAKDOWN TABLE
    # ═══════════════════════════════════════════════════════════════════════
    story.append(_SectionHeader("Score Breakdown by Dimension", CONTENT_W))
    story.append(Spacer(1, 6))
    story.append(_score_breakdown_table(breakdown, CONTENT_W))
    story.append(Spacer(1, 12))

    # ═══════════════════════════════════════════════════════════════════════
    # OVERALL FIT SUMMARY
    # ═══════════════════════════════════════════════════════════════════════
    if overall_fit:
        story.append(_SectionHeader("Overall Candidate Fit Summary", CONTENT_W))
        story.append(Spacer(1, 6))
        story.append(Table([[Paragraph(overall_fit, S["narrative"])]],
                            colWidths=[CONTENT_W], style=[
            ("BACKGROUND",    (0,0),(-1,-1), colors.HexColor("#EBF5FB")),
            ("BOX",           (0,0),(-1,-1), 0.5, _ACCENT_BLUE),
            ("LEFTPADDING",   (0,0),(-1,-1), 12), ("RIGHTPADDING",  (0,0),(-1,-1), 12),
            ("TOPPADDING",    (0,0),(-1,-1), 10), ("BOTTOMPADDING", (0,0),(-1,-1), 10),
        ]))
        story.append(Spacer(1, 12))



    # ═══════════════════════════════════════════════════════════════════════
    # KEY STRENGTHS  &  GAPS (FIXED)
    # ═══════════════════════════════════════════════════════════════════════

    from reportlab.platypus import KeepTogether ,PageBreak # type: ignore

    strengths_section = []

    # Header
    strengths_section.append(_SectionHeader("Key Strengths & Gaps", CONTENT_W))
    strengths_section.append(Spacer(1, 6))

    COL = (CONTENT_W - 8) / 2

    def _bullet_cell(items, icon, icon_color):
        cell = []
        for item in items:
            cell.append(Paragraph(
                f'<font color="{icon_color}"><b>{icon}</b></font>  {item}',
                S["bullet"]
            ))
        return cell or [Paragraph("None identified", S["small"])]

    str_cell = _bullet_cell(key_strengths, "&#10003;", "#27AE60")
    gap_cell = _bullet_cell(gaps,          "&#10007;", "#C0392B")

    # Column headers
    strengths_section.append(Table([[
        Paragraph('<font color="#27AE60"><b>KEY STRENGTHS</b></font>',
                ParagraphStyle("sh", fontName="Helvetica-Bold", fontSize=9, leading=12)),
        Paragraph('<font color="#C0392B"><b>GAPS / CONCERNS</b></font>',
                ParagraphStyle("gh", fontName="Helvetica-Bold", fontSize=9, leading=12)),
    ]], colWidths=[COL, COL], style=[
        ("LEFTPADDING",   (0,0),(-1,-1), 8),
        ("BOTTOMPADDING", (0,0),(-1,-1), 4),
    ]))

    # Content tables
    strengths_section.append(Table([[
        Table([[p] for p in str_cell], colWidths=[COL - 16], style=[
            ("BACKGROUND",    (0,0),(-1,-1), colors.HexColor("#EAF9EF")),
            ("BOX",           (0,0),(-1,-1), 0.5, colors.HexColor("#A9DFBF")),
            ("TOPPADDING",    (0,0),(-1,-1), 7),
            ("BOTTOMPADDING", (0,0),(-1,-1), 7),
            ("LEFTPADDING",   (0,0),(-1,-1), 9),
            ("RIGHTPADDING",  (0,0),(-1,-1), 9),
        ]),
        Table([[p] for p in gap_cell], colWidths=[COL - 16], style=[
            ("BACKGROUND",    (0,0),(-1,-1), colors.HexColor("#FDEDEC")),
            ("BOX",           (0,0),(-1,-1), 0.5, colors.HexColor("#F5B7B1")),
            ("TOPPADDING",    (0,0),(-1,-1), 7),
            ("BOTTOMPADDING", (0,0),(-1,-1), 7),
            ("LEFTPADDING",   (0,0),(-1,-1), 9),
            ("RIGHTPADDING",  (0,0),(-1,-1), 9),
        ]),
    ]], colWidths=[COL, COL], style=[
        ("LEFTPADDING",  (0,0),(-1,-1), 4),
        ("RIGHTPADDING", (0,0),(-1,-1), 4),
        ("VALIGN",       (0,0),(-1,-1), "TOP"),
    ]))

    # FINAL ADD (VERY IMPORTANT)
    # Force section to start clean on new page
    story.append(PageBreak())
    story.extend(strengths_section)
    story.append(Spacer(1, 12))


    # ═══════════════════════════════════════════════════════════════════════
    # SKILLS ANALYSIS  (fully redesigned)
    # ═══════════════════════════════════════════════════════════════════════
    story.append(_SectionHeader("Skills Analysis", CONTENT_W, bg=_TEAL))
    story.append(Spacer(1, 8))

    # ── Colour legend ────────────────────────────────────────────────────────
    story.append(_colour_legend(CONTENT_W, show_nice=bool(jd_sec_skills)))
    story.append(Spacer(1, 10))

    # ── CORE SKILLS (JD Required) ────────────────────────────────────────────
    story.append(_sub_label(
        left_text  = '<font color="#1E8449"><b>CORE SKILLS</b></font>  '
                     '<font color="#7F8C8D">(Required by JD)</font>',
        right_text = (f'<font color="#27AE60"><b>{req_matched} matched</b></font>  '
                      f'<font color="#C0392B"><b>{len(missing_req)} missing</b></font>  '
                      f'<font color="#7F8C8D">of {len(jd_core_skills)}</font>'),
        content_w  = CONTENT_W,
    ))
    story.append(Spacer(1, 5))
    if jd_core_skills:
        story.append(_jd_core_pill_grid(jd_core_skills, matched_req_set, CONTENT_W, S))
    else:
        story.append(Paragraph("No required skills listed in JD.", S["small"]))
    story.append(Spacer(1, 10))

    # ── SECONDARY SKILLS (JD Nice-to-Have) ───────────────────────────────────
    story.append(_sub_label(
        left_text  = '<font color="#154360"><b>SECONDARY SKILLS</b></font>  '
                     '<font color="#7F8C8D">(Nice to Have)</font>',
        right_text = (f'<font color="#117A8B"><b>{len(matched_nice)} matched</b></font>  '
                      f'<font color="#7F8C8D">of {len(jd_sec_skills)}</font>'),
        content_w  = CONTENT_W,
    ))
    story.append(Spacer(1, 5))
    if jd_sec_skills:
        story.append(_jd_secondary_pill_grid(jd_sec_skills, matched_nice_set, CONTENT_W, S))
    else:
        story.append(Paragraph("No secondary skills listed in JD.", S["small"]))
    story.append(Spacer(1, 12))

    # ── CANDIDATE'S SKILLS  (all skills on resume, colour-coded) ─────────────
    story.append(_sub_label(
        left_text  = f'<b>ALL SKILLS ON RESUME</b>',
        right_text = f'<font color="#7F8C8D">{len(all_skills)} skills listed</font>',
        content_w  = CONTENT_W,
    ))
    story.append(Spacer(1, 5))

    if all_skills:
        # Sort: core matches first → nice matches → rest
        core_m = [s for s in all_skills if s.lower() in matched_req_set]
        nice_m = [s for s in all_skills if s.lower() in matched_nice_set and s.lower() not in matched_req_set]
        rest   = [s for s in all_skills if s.lower() not in matched_req_set and s.lower() not in matched_nice_set]
        ordered = core_m + nice_m + rest
        story.append(_candidate_skill_grid(ordered, matched_req_set, matched_nice_set, CONTENT_W, S))
    else:
        story.append(Paragraph("No skills listed on resume.", S["small"]))

    story.append(Spacer(1, 14))

    doc.build(story)
    return output_path


# ---------------------------------------------------------------------------
# BATCH ENTRY POINT
# ---------------------------------------------------------------------------
def generate_screening_reports(
    batch_data: Dict[str, Any],
    output_dir: str = "screening_reports",
) -> List[str]:
    """
    Generate one PDF per candidate. Candidates are ranked by score (desc)
    and each PDF shows a rank badge on the header bar.
    """
    os.makedirs(output_dir, exist_ok=True)

    batch_name      = batch_data.get("batch_name", "screening")
    batch_timestamp = batch_data.get("batch_timestamp", "")
    results         = batch_data.get("results", [])

    if not results:
        print("[PDF] No results found.")
        return []

    ranked   = sorted(results, key=lambda r: float(r.get("score", 0)), reverse=True)
    rank_map = {r.get("candidate"): i + 1 for i, r in enumerate(ranked)}
    total    = len(results)

    generated = []
    for i, candidate in enumerate(results, 1):
        raw_name  = candidate.get("candidate", f"candidate_{i}")
        safe_name = os.path.splitext(raw_name)[0]
        safe_name = "".join(c if c.isalnum() or c in "-_ " else "_" for c in safe_name).strip()
        out_path  = os.path.join(output_dir, f"{safe_name}_screening.pdf")
        jd_info   = candidate.get("jd_structured", {})

        try:
            build_candidate_pdf(
                candidate_data   = candidate,
                jd_info          = jd_info,
                output_path      = out_path,
                batch_name       = batch_name,
                batch_timestamp  = batch_timestamp,
                rank             = rank_map.get(raw_name, 0),
                total_candidates = total,
            )
            r = rank_map.get(raw_name, "?")
            print(f"[PDF] ({i}/{total}) Rank #{r} — {os.path.basename(out_path)}")
            generated.append(out_path)
        except Exception as e:
            print(f"[PDF] ERROR for {raw_name}: {e}")
            import traceback; traceback.print_exc()

    print(f"\n[PDF] Done — {len(generated)}/{total} PDFs → {output_dir}")
    return generated


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Generate resume screening PDFs from batch JSON.")
    ap.add_argument("--batch", required=True, help="Path to batch results JSON")
    ap.add_argument("--out",   default="screening_reports", help="Output directory")
    args = ap.parse_args()

    with open(args.batch, "r", encoding="utf-8") as f:
        data = json.load(f)

    paths = generate_screening_reports(data, output_dir=args.out)
    print(f"\nGenerated {len(paths)} PDF(s):")
    for p in paths:
        print(f"  {p}")
