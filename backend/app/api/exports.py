import csv
from html import escape
from io import BytesIO, StringIO

import plotly.io as pio
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

from app.api.models import AnalysisView, Evidence


def csv_export(item: Evidence) -> str:
    assert item.result
    output = StringIO(newline="")

    def safe(value: object) -> object:
        if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
            return "'" + value
        return value

    writer = csv.writer(output)
    writer.writerow(item.result.columns)
    writer.writerows([[safe(value) for value in row] for row in item.result.rows])
    return output.getvalue()


def sql_export(item: Evidence) -> str:
    import json

    return "-- Named bindings\n" + "".join(
        f"-- {name} = {json.dumps(value, ensure_ascii=True)}\n" for name, value in item.filters.items()
    ) + "\n" + item.sql + ";\n"


def markdown_export(view: AnalysisView) -> str:
    assert view.report
    report = view.report
    return "\n".join([
        f"# {report.title}", "", report.summary, "",
        *(f"- {finding.text} (query {finding.references[0].query_id})" for finding in report.findings if finding.references),
        "", "## Assumptions and limitations", "",
        *(f"- {note}" for note in report.assumptions + report.limitations),
        "", "## Evidence", "",
        *(f"- {item.title} · {', '.join(item.tables)} · {item.result.id if item.result else 'SQL preview'}"
          for item in report.evidence),
    ]) + "\n"


def interactive_chart(view: AnalysisView) -> str:
    assert view.report and view.report.chart
    chart = view.report.chart
    return pio.to_html({"data": chart.data, "layout": chart.layout}, include_plotlyjs=True, full_html=True)


def pdf_export(view: AnalysisView) -> bytes:
    assert view.report
    report = view.report
    stream = BytesIO()
    styles = getSampleStyleSheet()
    styles["Title"].textColor = colors.HexColor("#172b4d")
    styles["Heading2"].textColor = colors.HexColor("#2369d5")
    story = [Paragraph("QUERYPILOT AI", styles["Heading2"]), Spacer(1, .17 * inch),
             Paragraph(escape(report.title), styles["Title"]),
             Paragraph(escape(report.summary), styles["BodyText"])]
    sections = {
        "Key findings": [finding.text for finding in report.findings],
        "Evidence": [f"{item.title} · {', '.join(item.tables)} · {item.result.row_count if item.result else 0} returned rows"
                     for item in report.evidence],
        "Assumptions and limitations": report.assumptions + report.limitations,
    }
    for title, lines in sections.items():
        if lines:
            story.append(Paragraph(title, styles["Heading2"]))
            for line in lines:
                story.append(Paragraph(escape(line), styles["BodyText"]))
                story.append(Spacer(1, .05 * inch))
    SimpleDocTemplate(stream, title=report.title, author="QueryPilot AI").build(story)
    return stream.getvalue()
