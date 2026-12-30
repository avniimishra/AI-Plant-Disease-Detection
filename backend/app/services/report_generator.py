"""PDF report generation for PlantGuard AI prediction records."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape as _xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _format_class_name(class_name: str) -> str:
    """Format a PlantVillage class name into a human-readable label."""
    if not isinstance(class_name, str) or not class_name.strip():
        return "Unknown"
    return " ".join(class_name.replace("___", " ").replace("_", " ").split())


def _format_confidence(value: Any) -> str:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return "N/A"
    percent = num * 100 if 0 <= num <= 1 else num
    return f"{percent:.1f}%"


def _format_timestamp(value: datetime | None) -> str:
    if value is None:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    dt = value
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _safe_text(value: Any, fallback: str = "N/A") -> str:
    if value is None:
        return fallback
    text = str(value).strip()
    return text or fallback


def _bullets(items: Any, limit: int = 6) -> list[str]:
    if not isinstance(items, list):
        return []
    cleaned: list[str] = []
    for item in items[:limit]:
        text = str(item).strip()
        if text:
            cleaned.append(text)
    return cleaned


def _bullet_paragraphs(items: Any, style: ParagraphStyle, limit: int = 6) -> list[Paragraph]:
    bullet_items = _bullets(items, limit=limit)
    if not bullet_items:
        return [Paragraph("- Not available.", style)]
    return [Paragraph(f"- {_escape(text)}", style) for text in bullet_items]


def _escape(text: str) -> str:
    """Escape text for ReportLab Paragraph (XML-safe, strips control chars)."""
    cleaned = "".join(ch for ch in text if ch in "\t\n\r" or ord(ch) >= 32)
    return _xml_escape(cleaned)


def generate_prediction_report(
    *,
    record: Any,
    user: Any,
    advisory: dict[str, Any] | None = None,
) -> BytesIO:
    """
    Build a styled PDF diagnostic report for a prediction record.

    Returns an in-memory BytesIO buffer positioned at the start.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"PlantGuard AI Report #{getattr(record, 'id', '')}",
        author="PlantGuard AI",
    )

    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="PGTitle",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#14532d"),
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            name="PGSubtitle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#475569"),
            spaceAfter=10,
        )
    )
    styles.add(
        ParagraphStyle(
            name="PGSection",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=12,
            leading=14,
            textColor=colors.HexColor("#166534"),
            spaceBefore=8,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            name="PGBody",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#1f2937"),
            spaceAfter=2,
        )
    )
    styles.add(
        ParagraphStyle(
            name="PGBullet",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#1f2937"),
            leftIndent=8,
            bulletIndent=2,
            spaceAfter=2,
        )
    )
    styles.add(
        ParagraphStyle(
            name="PGSmall",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=8,
            leading=10,
            textColor=colors.HexColor("#64748b"),
            spaceAfter=2,
        )
    )

    story: list[Any] = []

    report_id = getattr(record, "id", "N/A")
    created_at = getattr(record, "created_at", None)
    timestamp = _format_timestamp(created_at)

    # Header
    story.append(Paragraph("PlantGuard AI &mdash; Plant Disease Diagnostic Report", styles["PGTitle"]))
    story.append(
        Paragraph(
            f"<b>Report ID:</b> #{_escape(str(report_id))} &nbsp;|&nbsp; "
            f"<b>Generated:</b> {_escape(timestamp)}",
            styles["PGSubtitle"],
        )
    )
    story.append(
        Table(
            [[""]],
            colWidths=[doc.width],
            style=TableStyle(
                [
                    ("LINEBELOW", (0, 0), (-1, -1), 1, colors.HexColor("#86efac")),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            ),
        )
    )
    story.append(Spacer(1, 4 * mm))

    # User & scan info
    story.append(Paragraph("Scan Details", styles["PGSection"]))
    full_name = _safe_text(getattr(user, "full_name", None), "N/A")
    email = _safe_text(getattr(user, "email", None), "N/A")
    filename = _safe_text(getattr(record, "image_filename", None), "N/A")
    info_data = [
        [Paragraph("<b>Full name</b>", styles["PGBody"]), Paragraph(_escape(full_name), styles["PGBody"])],
        [Paragraph("<b>Email</b>", styles["PGBody"]), Paragraph(_escape(email), styles["PGBody"])],
        [Paragraph("<b>Scanned image</b>", styles["PGBody"]), Paragraph(_escape(filename), styles["PGBody"])],
        [Paragraph("<b>Scan time</b>", styles["PGBody"]), Paragraph(_escape(timestamp), styles["PGBody"])],
    ]
    info_table = Table(info_data, colWidths=[38 * mm, doc.width - 38 * mm])
    info_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f0fdf4")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#bbf7d0")),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#dcfce7")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(info_table)

    # Primary diagnosis
    story.append(Paragraph("Primary Diagnosis", styles["PGSection"]))
    predicted_class = _safe_text(getattr(record, "predicted_class", None), "Unknown")
    confidence = getattr(record, "confidence", None)
    diag_table = Table(
        [
            [
                Paragraph("<b>Predicted condition</b>", styles["PGBody"]),
                Paragraph(_escape(_format_class_name(predicted_class)), styles["PGBody"]),
            ],
            [
                Paragraph("<b>Confidence</b>", styles["PGBody"]),
                Paragraph(_escape(_format_confidence(confidence)), styles["PGBody"]),
            ],
        ],
        colWidths=[38 * mm, doc.width - 38 * mm],
    )
    diag_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#ecfdf5")),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#86efac")),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#bbf7d0")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.append(diag_table)

    # Top-3 predictions
    story.append(Paragraph("Top Predictions", styles["PGSection"]))
    top_k = []
    raw_top_k = getattr(record, "top_k_json", "[]")
    if isinstance(raw_top_k, str):
        try:
            parsed = json.loads(raw_top_k)
            if isinstance(parsed, list):
                top_k = parsed
        except Exception:
            top_k = []
    elif isinstance(raw_top_k, list):
        top_k = raw_top_k

    table_rows = [
        [
            Paragraph("<b>Rank</b>", styles["PGBody"]),
            Paragraph("<b>Disease / Class</b>", styles["PGBody"]),
            Paragraph("<b>Confidence</b>", styles["PGBody"]),
        ]
    ]
    if top_k:
        for idx, item in enumerate(top_k[:3], start=1):
            if not isinstance(item, dict):
                continue
            name = item.get("class_name") or item.get("className") or item.get("predicted_class") or "Unknown"
            conf = item.get("confidence")
            table_rows.append(
                [
                    Paragraph(str(idx), styles["PGBody"]),
                    Paragraph(_escape(_format_class_name(str(name))), styles["PGBody"]),
                    Paragraph(_escape(_format_confidence(conf)), styles["PGBody"]),
                ]
            )
    if len(table_rows) == 1:
        table_rows.append(
            [
                Paragraph("1", styles["PGBody"]),
                Paragraph(_escape(_format_class_name(predicted_class)), styles["PGBody"]),
                Paragraph(_escape(_format_confidence(confidence)), styles["PGBody"]),
            ]
        )

    pred_table = Table(table_rows, colWidths=[16 * mm, doc.width - 16 * mm - 30 * mm, 30 * mm])
    pred_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dcfce7")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7fee7")]),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#bbf7d0")),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d1fae5")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(pred_table)

    # Advisory summary
    story.append(Paragraph("Grounded Advisory Summary", styles["PGSection"]))
    advisory = advisory or {}
    source = None
    sources = advisory.get("sources")
    if isinstance(sources, list) and sources:
        source = sources[0] if isinstance(sources[0], dict) else None

    if source:
        condition_name = _safe_text(source.get("disease_name"), _format_class_name(predicted_class))
        crop = _safe_text(source.get("crop"), "N/A")
        story.append(
            Paragraph(
                f"<b>Knowledge base match:</b> {_escape(condition_name)} ({_escape(crop)})",
                styles["PGBody"],
            )
        )
        story.append(Spacer(1, 2 * mm))

        story.append(Paragraph("<b>Symptoms</b>", styles["PGBody"]))
        for p in _bullet_paragraphs(source.get("symptoms"), styles["PGBullet"]):
            story.append(p)
        story.append(Spacer(1, 2 * mm))

        story.append(Paragraph("<b>Likely causes / risk factors</b>", styles["PGBody"]))
        for p in _bullet_paragraphs(source.get("causes"), styles["PGBullet"]):
            story.append(p)
        story.append(Spacer(1, 2 * mm))

        story.append(Paragraph("<b>Organic treatment options</b>", styles["PGBody"]))
        for p in _bullet_paragraphs(source.get("organic_treatment"), styles["PGBullet"]):
            story.append(p)
        story.append(Spacer(1, 2 * mm))

        story.append(Paragraph("<b>Chemical treatment options</b>", styles["PGBody"]))
        for p in _bullet_paragraphs(source.get("chemical_treatment"), styles["PGBullet"]):
            story.append(p)
        story.append(Spacer(1, 2 * mm))

        story.append(Paragraph("<b>Prevention tips</b>", styles["PGBody"]))
        for p in _bullet_paragraphs(source.get("prevention"), styles["PGBullet"]):
            story.append(p)
    else:
        story.append(
            Paragraph(
                "No grounded advisory could be generated for this record. "
                "Please consult the AI assistant or a local agricultural expert for guidance.",
                styles["PGBody"],
            )
        )

    story.append(Spacer(1, 5 * mm))
    story.append(
        Table(
            [[""]],
            colWidths=[doc.width],
            style=TableStyle(
                [
                    ("LINEABOVE", (0, 0), (-1, -1), 0.75, colors.HexColor("#d1d5db")),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                ]
            ),
        )
    )
    story.append(
        Paragraph(
            "<i>Safety note: This report is AI-assisted and for informational purposes only. "
            "Confirm the diagnosis in the field before acting. Follow product labels and local regulations "
            "when using any treatment, and consult a local agricultural extension service for region-specific advice.</i>",
            styles["PGSmall"],
        )
    )

    doc.build(story)
    buffer.seek(0)
    return buffer
