"""Render the PDF sample documents in samples/docs/ (requires reportlab).

The PDFs are committed; this script exists so they can be regenerated and so
it is clear exactly what is in them. Run: make sample-pdfs
"""

from __future__ import annotations

import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

OUT = Path(__file__).resolve().parents[1] / "samples" / "docs"
styles = getSampleStyleSheet()
P, H, SMALL = styles["BodyText"], styles["Heading2"], styles["Normal"]


def _doc(name: str):
    return SimpleDocTemplate(str(OUT / name), pagesize=LETTER, leftMargin=0.7 * inch, rightMargin=0.7 * inch,
                             topMargin=0.6 * inch, bottomMargin=0.6 * inch, invariant=1)


GRID = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 9),
                   ("VALIGN", (0, 0), (-1, -1), "TOP")])
PLAIN = TableStyle([("FONTSIZE", (0, 0), (-1, -1), 9), ("VALIGN", (0, 0), (-1, -1), "TOP")])


def standard_form() -> None:
    """Structured form, all fields present, sums reconcile, executed signatures."""
    story = [
        Paragraph("CHANGE ORDER", H),
        Table([
            ["PROJECT:", "Riverside Community Health Center - Phase 2", "CHANGE ORDER NUMBER:", "004"],
            ["", "1180 Riverside Dr, Columbus, OH", "DATE:", "03/14/2025"],
            ["TO CONTRACTOR:", "Keystone Builders, LLC", "CONTRACT NO.:", "RCH-2024-117"],
            ["ARCHITECT'S PROJECT NUMBER:", "23-0418", "CONTRACT DATE:", "06/03/2024"],
            ["REQUESTED BY:", "Owner (Franklin County Health District)", "", ""],
        ], colWidths=[1.7 * inch, 2.6 * inch, 1.6 * inch, 1.1 * inch], style=PLAIN),
        Spacer(1, 10),
        Paragraph("<b>THE CONTRACT IS CHANGED AS FOLLOWS:</b>", P),
        Paragraph("Furnish and install four (4) additional exam room sinks with associated domestic water, "
                  "waste and vent piping in rooms 214-217 per ASI-07 and revised sheet P-201.", P),
        Spacer(1, 6),
        Table([
            ["Plumbing labor and material", "$14,200.00"],
            ["Casework modifications", "$2,950.00"],
            ["General conditions & fee", "$1,600.00"],
            ["Total", "$18,750.00"],
        ], colWidths=[4.0 * inch, 1.4 * inch], style=PLAIN),
        Spacer(1, 10),
        Table([
            ["The original Contract Sum was", "$2,415,000.00"],
            ["The net change by previously authorized Change Orders", "$38,420.00"],
            ["The Contract Sum prior to this Change Order was", "$2,453,420.00"],
            ["The Contract Sum will be increased by this Change Order in the amount of", "$18,750.00"],
            ["The new Contract Sum including this Change Order will be", "$2,472,170.00"],
        ], colWidths=[5.0 * inch, 1.4 * inch], style=PLAIN),
        Paragraph("The Contract Time will be increased by five (5) days.", P),
        Paragraph("The date of Substantial Completion as of the date of this Change Order therefore is 09/19/2025.", P),
        Spacer(1, 14),
        Paragraph("NOT VALID UNTIL SIGNED BY THE ARCHITECT, CONTRACTOR AND OWNER.", SMALL),
        Table([
            ["ARCHITECT", "CONTRACTOR", "OWNER"],
            ["Halverson Rowe Architects", "Keystone Builders, LLC", "Franklin County Health District"],
            ["BY: /s/ M. Halverson", "BY: /s/ R. Delgado", "BY: /s/ T. Okafor"],
            ["DATE: 03/17/2025", "DATE: 03/18/2025", "DATE: 03/21/2025"],
        ], colWidths=[2.3 * inch] * 3, style=GRID),
    ]
    _doc("co_001_standard_form.pdf").build(story)


def credit_table() -> None:
    """Deductive change order: amounts in parentheses, net credit, no time change."""
    story = [
        Paragraph("LAKESHORE REGIONAL TRANSIT AUTHORITY", H),
        Paragraph("CONSTRUCTION CHANGE ORDER", styles["Heading3"]),
        Table([
            ["Project:", "Eastside Bus Maintenance Facility"],
            ["Contract #:", "LRTA-C-22-0391"],
            ["C.O. No.:", "11"],
            ["Date Issued:", "February 6, 2025"],
            ["Initiated By:", "Lakeshore Regional Transit Authority (Owner)"],
            ["Status:", "APPROVED"],
        ], colWidths=[1.4 * inch, 4.5 * inch], style=PLAIN),
        Spacer(1, 8),
        Paragraph("<b>Description of Change:</b>", P),
        Paragraph("Delete the automatic irrigation system and associated controller at the north landscape buffer "
                  "(Spec Section 32 84 00). Owner will provide hand watering during the plant establishment period. "
                  "Contractor to restore planting beds where irrigation trenching was started.", P),
        Spacer(1, 8),
        Paragraph("<b>Cost Breakdown</b>", P),
        Table([
            ["Item", "Description", "Amount"],
            ["1", "Irrigation piping, heads and valves - deduct", "($9,860.00)"],
            ["2", "Irrigation controller and wiring - deduct", "($3,120.00)"],
            ["3", "Restore planting beds - add", "$500.00"],
            ["", "Net Change Order Amount:", "($12,480.00) CREDIT"],
        ], colWidths=[0.5 * inch, 4.0 * inch, 1.6 * inch], style=GRID),
        Spacer(1, 8),
        Paragraph("No change in Contract Time.", P),
        Spacer(1, 14),
        Table([
            ["Owner's Representative", "Contractor"],
            ["Sandra Whitfield  2/10/2025", "Great Lakes Civil Builders  2/7/2025"],
        ], colWidths=[3.2 * inch, 3.2 * inch], style=GRID),
    ]
    _doc("co_002_credit_table.pdf").build(story)


def time_only() -> None:
    """No cost; time impact stated only as two completion dates; dd Month yyyy date."""
    story = [
        Paragraph("CHANGE ORDER", H),
        Table([
            ["Owner:", "Cedar Valley School District"],
            ["Project:", "Cedar Valley Middle School Gymnasium Addition"],
            ["Contract Number:", "CVSD-2024-GYM-01"],
            ["Change Order No:", "3"],
            ["Date:", "8 July 2025"],
        ], colWidths=[1.5 * inch, 4.5 * inch], style=PLAIN),
        Spacer(1, 8),
        Paragraph("<b>Reason:</b> Owner-requested delay of structural steel erection so the site can be used for "
                  "the district summer camp program (requested by Cedar Valley School District, letter of 06/27/2025).", P),
        Paragraph("<b>Description:</b> Resequence structural steel erection to begin after August 4, 2025. "
                  "No change to the scope of work.", P),
        Spacer(1, 6),
        Paragraph("<b>Contract Sum:</b> No change ($0.00).", P),
        Paragraph("<b>Contract Time:</b>", P),
        Table([
            ["Original Substantial Completion Date:", "June 30, 2026"],
            ["Revised Substantial Completion Date:", "July 21, 2026"],
        ], colWidths=[2.8 * inch, 2.0 * inch], style=PLAIN),
        Spacer(1, 14),
        Paragraph("<b>Approved:</b>", P),
        Table([
            ["Owner: Cedar Valley School District", "Signed: Dr. A. Mensah, Superintendent", "07/11/2025"],
            ["Architect: Northfield Design Studio", "Signed: J. Park", "07/10/2025"],
            ["Contractor: Prairie State Constructors", "Signed: L. Haugen", "07/09/2025"],
        ], colWidths=[2.6 * inch, 2.6 * inch, 1.0 * inch], style=GRID),
    ]
    _doc("co_006_time_only.pdf").build(story)


def letter() -> None:
    """Narrative letter: five dollar amounts, only one is the change; unsigned."""
    body = [
        "SUMMIT RIDGE CONSTRUCTION, INC.",
        "2200 Foundry Lane, Suite 400, Denver, CO 80216",
        "",
        "March 3rd, 2025",
        "",
        "Ms. Elena Vasquez, Facilities Director",
        "Aurora Ridge Senior Living",
        "9100 E. Alameda Ave, Aurora, CO 80012",
        "",
        "Re: Aurora Ridge Senior Living - Memory Care Wing",
        "Contract No. ARSL-0922",
        "Change Order No. 2 - Owner-Requested Nurse Call System Upgrade",
    ]
    story = [Paragraph(line or "&nbsp;", SMALL) for line in body]
    story += [
        Spacer(1, 8),
        Paragraph("Dear Ms. Vasquez,", P),
        Paragraph("As requested by Aurora Ridge Senior Living in your letter of February 12, 2025, this Change Order "
                  "No. 2 upgrades the specified nurse call system to the wireless platform with resident wander "
                  "management in all 24 memory care suites.", P),
        Paragraph("The original contract amount of $6,840,000.00 was previously adjusted by Change Order No. 1 "
                  "(+$57,300.00), for a current contract value of $6,897,300.00. This Change Order No. 2 adds "
                  "$31,200.00, bringing the revised contract value to $6,928,500.00. Retainage will continue to be "
                  "held at 5%.", P),
        Paragraph("The completion date will be extended by fourteen (14) calendar days, to October 17, 2025.", P),
        Paragraph("Please countersign below to indicate approval. Work will not proceed until this change order "
                  "is executed.", P),
        Spacer(1, 8),
        Paragraph("Sincerely,", P),
        Paragraph("Daniel Kwan, Project Manager", P),
        Spacer(1, 16),
        Paragraph("ACCEPTED: ____________________________   Date: ______________", P),
        Paragraph("Aurora Ridge Senior Living", SMALL),
    ]
    _doc("co_010_letter_many_amounts.pdf").build(story)


def scanned() -> None:
    """A 'scan': page drawn only with vector shapes, so there is no text layer."""
    c = canvas.Canvas(str(OUT / "co_011_scanned_no_text_layer.pdf"), pagesize=LETTER, invariant=1)
    w, h = LETTER
    c.setStrokeColor(colors.grey)
    c.rect(0.7 * inch, 0.7 * inch, w - 1.4 * inch, h - 1.4 * inch)
    y = h - 1.2 * inch
    for i in range(28):  # fake "lines of text" as strokes
        c.setLineWidth(3)
        c.line(1.0 * inch, y, (1.0 + 2 + (i * 37 % 40) / 10) * inch, y)
        y -= 0.3 * inch
    c.showPage()
    c.save()


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for fn in (standard_form, credit_table, time_only, letter, scanned):
        fn()
        print(f"built {fn.__name__}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
