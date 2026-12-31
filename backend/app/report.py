"""P1 ReportLab PDF evidence report generator."""
from __future__ import annotations

import io
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .evidence import resolve_artifact_file
from .money import format_minor_inr

NAVY = colors.HexColor("#0B192C")
TEAL = colors.HexColor("#0D9488")
RED = colors.HexColor("#DC2626")
AMBER = colors.HexColor("#D97706")
GREEN = colors.HexColor("#059669")
SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F1F5F9")


def _status_color(status: str) -> colors.Color:
    if status == "FLAG":
        return RED
    if status == "REVIEW":
        return AMBER
    if status == "PASS":
        return GREEN
    return SLATE


def build_pdf_report(run: dict[str, Any]) -> bytes:
    """Build a date-stamped PDF evidence report from stored redacted run evidence."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=1.6 * cm,
        rightMargin=1.6 * cm,
        topMargin=1.6 * cm,
        bottomMargin=1.6 * cm,
        title=f"TrapProof Evidence Report - {run['id']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TPTitle", parent=styles["Heading1"], fontSize=20, textColor=NAVY, spaceAfter=4)
    subtitle_style = ParagraphStyle("TPSub", parent=styles["Normal"], fontSize=9.5, textColor=SLATE, spaceAfter=12)
    h2_style = ParagraphStyle("TPH2", parent=styles["Heading2"], fontSize=13, textColor=NAVY, spaceBefore=14, spaceAfter=6)
    body_style = ParagraphStyle("TPBody", parent=styles["Normal"], fontSize=9, leading=13, textColor=colors.HexColor("#1E293B"))
    small_style = ParagraphStyle("TPSmall", parent=styles["Normal"], fontSize=8, leading=11, textColor=SLATE)

    story: list[Any] = []
    story.append(Paragraph("TrapProof 2.0 — Evidence Report", title_style))
    story.append(
        Paragraph(
            f"Run ID: <b>{run['id']}</b> &nbsp;|&nbsp; Status: <b>{run['status'].upper()}</b> &nbsp;|&nbsp; "
            f"Rules v{run.get('rule_version', '2.0.0')} &nbsp;|&nbsp; Flow: {run['flow_id']}",
            subtitle_style,
        )
    )

    # Disclaimer box
    disc = Table(
        [[Paragraph(
            "<b>Audit Aid Notice:</b> TrapProof reports reproducible test-specific observations for human review. "
            "It does <b>not</b> issue legal verdicts, public trust scores, or compliance certificates. "
            "Only redacted local evidence from the configured test target is included.",
            small_style,
        )]],
        colWidths=[17.8 * cm],
    )
    disc.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ECFDF5")),
        ("BOX", (0, 0), (-1, -1), 0.75, TEAL),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(disc)
    story.append(Spacer(1, 10))

    # Run Metadata
    meta_rows = [
        ["Target URL", run["target"]],
        ["Started (UTC)", run.get("started_at") or "—"],
        ["Finished (UTC)", run.get("finished_at") or "—"],
        ["Duration", f"{(run.get('duration_ms') or 0) / 1000:.2f}s"],
        ["Parent Run (Replay)", run.get("parent_run_id") or "Original run"],
    ]
    meta_tbl = Table(meta_rows, colWidths=[4.2 * cm, 13.6 * cm])
    meta_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
        ("TEXTCOLOR", (0, 0), (0, -1), NAVY),
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(meta_tbl)

    # Financial Impact Summary
    impact = run.get("impact") or {}
    if impact:
        story.append(Paragraph("Consumer Financial Impact Summary", h2_style))
        curr = impact.get("currency", "INR")
        if curr == "UNKNOWN":
            story.append(Paragraph(f"<i>{xml_escape(str(impact.get('uncertainty_note') or 'Unknown currency prevents arithmetic.'))}</i>", body_style))
        else:
            rows = [["Line Item", "Classification", "Amount", "Rules"]]
            for line in impact.get("lines", []):
                rows.append([
                    str(line.get("label", ""))[:46],
                    str(line.get("classification", "")).upper(),
                    format_minor_inr(int(line.get("amount_minor", 0)), curr),
                    ", ".join(line.get("flagged_by", [])) or "—",
                ])
            rows.append([
                "Final Checkout Total",
                "OBSERVED",
                format_minor_inr(int(impact.get("final_checkout_minor") or 0), curr),
                "",
            ])
            pct = impact.get("flagged_percent_of_baseline")
            rows.append([
                f"Potential Flagged Amount ({pct or 'n/a'})",
                "DEDUPLICATED",
                format_minor_inr(int(impact.get("potential_flagged_minor") or 0), curr),
                f"{impact.get('deduplicated_items_count', 0)} item(s)",
            ])
            imp_tbl = Table(rows, colWidths=[7.4 * cm, 3.0 * cm, 3.0 * cm, 4.4 * cm])
            imp_tbl.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -3), [colors.white, LIGHT_BG]),
                ("BACKGROUND", (0, -2), (-1, -2), colors.HexColor("#E2E8F0")),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#FEE2E2")),
                ("FONTNAME", (0, -2), (-1, -1), "Helvetica-Bold"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(imp_tbl)
            story.append(Spacer(1, 4))
            story.append(Paragraph(xml_escape(str(impact.get("denominator_note", ""))), small_style))

    # Replay Comparison if present
    rc = run.get("replay_comparison")
    if rc:
        story.append(Paragraph(f"Proof Replay Comparison — Verdict: {rc['overall_verdict'].upper()}", h2_style))
        c_rows = [["Rule", "Previous", "Re-test", "Verdict"]]
        for c in rc.get("comparisons", []):
            c_rows.append([c["category"], c["old_status"], c["new_status"], c["verdict"].upper()])
        ct = Table(c_rows, colWidths=[6.6 * cm, 3.5 * cm, 3.5 * cm, 4.2 * cm])
        ct.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), TEAL),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ]))
        story.append(ct)

    # Findings
    story.append(Paragraph("Rule Findings & Evidence Links", h2_style))
    for f in run.get("findings", []):
        st = f["status"]
        hdr = Table(
            [[
                Paragraph(f"<b>{xml_escape(str(f['category']))}</b> (v{xml_escape(str(f.get('rule_version', '2.0.0')))})", ParagraphStyle("FH", fontSize=10, textColor=colors.white)),
                Paragraph(f"<b>{xml_escape(str(st))}</b> | Confidence: {xml_escape(str(f['confidence_label']))}", ParagraphStyle("FS", fontSize=8.5, textColor=colors.white, alignment=2)),
            ]],
            colWidths=[11.2 * cm, 6.6 * cm],
        )
        hdr.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), _status_color(st)),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        detail_tbl = Table(
            [
                ["Expected", Paragraph(xml_escape(str(f["expected"])), body_style)],
                ["Actual", Paragraph(xml_escape(str(f["actual"])), body_style)],
                ["Reason", Paragraph(xml_escape(str(f["confidence_reason"])), body_style)],
                ["Suggested Fix", Paragraph(xml_escape(str(f["suggested_fix"])), body_style)],
                ["Locator", Paragraph(xml_escape(str(f.get("locator") or "—")), small_style)],
            ],
            colWidths=[3.0 * cm, 14.8 * cm],
        )
        detail_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
            ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (0, -1), 8.2),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(hdr)
        story.append(detail_tbl)
        story.append(Spacer(1, 8))

    # Screenshots (up to 4 redacted PNG artifacts)
    png_artifacts = [a for a in run.get("artifacts", []) if a.get("mime_type") == "image/png"][:4]
    if png_artifacts:
        story.append(Paragraph("Redacted Evidence Screenshots", h2_style))
        for art in png_artifacts:
            resolved = resolve_artifact_file(art["artifact_id"])
            if not resolved:
                continue
            path, _, label = resolved
            story.append(Paragraph(f"<b>{xml_escape(str(label))}</b> &nbsp;(SHA-256: {xml_escape(str(art['sha256'][:16]))}…)", small_style))
            story.append(Spacer(1, 3))
            try:
                rl_img = RLImage(str(path), width=16.5 * cm, height=9.5 * cm, kind="proportional")
                story.append(rl_img)
            except Exception:
                story.append(Paragraph("<i>(Screenshot could not be embedded)</i>", small_style))
            story.append(Spacer(1, 8))

    doc.build(story)
    return buf.getvalue()
