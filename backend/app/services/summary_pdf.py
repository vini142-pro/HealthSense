"""ReportLab PDF generator for doctor-visit triage summaries."""

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.schemas import TriageResult


def generate_doctor_summary_pdf(result: TriageResult) -> bytes:
    """Render a structured doctor-visit summary PDF from a TriageResult."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=48,
        rightMargin=48,
        topMargin=48,
        bottomMargin=48,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "HealthSenseTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#0F766E"),
        spaceAfter=6,
    )
    heading_style = ParagraphStyle(
        "HealthSenseHeading",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#0F172A"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = styles["BodyText"]
    body_style.fontSize = 9.5
    body_style.leading = 13

    summary = result.doctor_summary
    story = [
        Paragraph("HealthSense — Doctor-Visit Triage Summary", title_style),
        Paragraph(
            f"Session ID: {summary.session_id} &nbsp;|&nbsp; Generated: {summary.generated_at.strftime('%Y-%m-%d %H:%M UTC')}",
            body_style,
        ),
        Spacer(1, 8),
        Paragraph(
            f"<b>DISCLAIMER:</b> {summary.disclaimer}",
            ParagraphStyle(
                "DisclaimerBox",
                parent=body_style,
                backColor=colors.HexColor("#FEF3C7"),
                borderPadding=6,
                textColor=colors.HexColor("#78350F"),
            ),
        ),
        Spacer(1, 10),
    ]

    info_rows = [
        ["Urgency Level", summary.urgency_label],
        ["Reported Symptoms", ", ".join(summary.chief_symptoms) or "Not specified"],
        ["Duration", summary.duration],
        ["Severity", summary.severity],
        ["Body Region", summary.body_part or "Not specified"],
        ["Age", str(summary.age) if summary.age is not None else "Not specified"],
        [
            "Existing Conditions",
            ", ".join(summary.existing_conditions) if summary.existing_conditions else "None reported",
        ],
    ]
    table = Table(info_rows, colWidths=[150, 350])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#F1F5F9")),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(table)

    if summary.follow_up_qa:
        story.append(Paragraph("Follow-up Responses", heading_style))
        for key, value in summary.follow_up_qa.items():
            label = key.replace("_", " ").title()
            story.append(Paragraph(f"&bull; <b>{label}:</b> {value}", body_style))

    if summary.possible_explanations:
        story.append(Paragraph("Possible Explanations (Non-Diagnostic)", heading_style))
        for exp in summary.possible_explanations:
            story.append(
                Paragraph(
                    f"&bull; <b>{exp.name}</b> ({exp.likelihood}): {exp.rationale}",
                    body_style,
                )
            )

    story.append(Paragraph("General Next Steps", heading_style))
    for step in summary.general_guidance:
        story.append(Paragraph(f"&bull; {step}", body_style))

    if summary.while_waiting_guidance:
        story.append(Paragraph("While Waiting for Consultation (Safe Comfort & Intake Tips)", heading_style))
        for tip in summary.while_waiting_guidance:
            story.append(Paragraph(f"&bull; {tip}", body_style))

    story.append(Paragraph("Seek Urgent Care If", heading_style))
    for warning in summary.seek_urgent_care_if:
        story.append(Paragraph(f"&bull; {warning}", body_style))

    if result.citations:
        story.append(Paragraph("Trusted Reference Sources", heading_style))
        for cite in result.citations:
            story.append(Paragraph(f"&bull; {cite.source_org} — {cite.title} ({cite.url})", body_style))

    doc.build(story)
    return buffer.getvalue()
