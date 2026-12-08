"""Generate shareable synthetic manuscripts and author-known answer keys."""

import json
from pathlib import Path
import textwrap

import reportlab
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parent / "fixtures"
PAGE_SIZE = (612, 792)

# Expected changes are authored independently of the detector. Each key names
# one table cell or header, and the PDF drawing records its printed position.
CASES = [
    dict(name="01-grid-edits", description="Bordered table, isolated numeric, sign and unit edits",
         number="1", title="Bench instrument results", style="grid",
         headers=["Sample", "Accuracy", "Offset", "Latency"],
         rows=[["Alpha", "91.0%", "−2.4", "12 ms"], ["Beta", "83.1%", "0.5", "18 ms"],
               ["Gamma", "86.0%", "0.1", "22 ms"], ["Delta", "77.0%", "-1.8", "11 ms"]],
         edits=[("Alpha", "Offset", "2.4", ["sign"]), ("Beta", "Accuracy", "81.3%", ["number"]),
                ("Gamma", "Latency", "22 µs", ["unit"]), ("Delta", "Offset", "-1.3", ["number"])]),
    dict(name="02-booktabs-units", description="Three rules, unit in a heading and in a dedicated column",
         number="2", title="Transient response measurements", style="booktabs",
         headers=["Protocol", "Delay (ms)", "Amplitude", "Unit"],
         rows=[["Pulse A", "34.2", "−7.1", "kPa"], ["Pulse B", "41.8", "-10.3", "kPa"],
               ["Pulse C", "36.4", "5.1", "kPa"], ["Pulse D", "19.6", "3.0", "kPa"]],
         edits=[(None, "Delay (ms)", "Delay (s)", ["unit"]), ("Pulse B", "Unit", "Pa", ["unit"])]),
    dict(name="03-repage-reorder", description="Table moves to page 2 and changes from grid to three rules, with row and column reordering",
         number="S1", title="Measurements by site", style="grid", new_style="booktabs", new_page=2,
         headers=["Site", "Rate", "Offset", "Power"],
         rows=[["East", "1.20e-3", "-0.4", "27 mW"], ["West", "2.50e-3", "−0.6", "31 mW"],
               ["North", "1.16e-3", "0.3", "18 mW"], ["South", "2.66e-3", "0.1", "8 mW"]],
         order=[2, 1, 3, 0], columns=[0, 3, 1, 2],
         edits=[("East", "Rate", "1.21e-3", ["number"]), ("West", "Offset", "0.6", ["sign"]),
                ("North", "Power", "18 MW", ["unit"])]),
    dict(name="04-format-control", description="Value-preserving typography, moving rows, and changed surrounding prose",
         number="4", title="Calibration readings", style="booktabs", new_y=629,
         headers=["Standard", "Voltage", "Time", "Frequency"],
         rows=[["Reference A", "-8.1 V", "5 µs", "1,250.0 Hz"], ["Reference B", "−0.21 V", "12 s", "2e-3 Hz"],
               ["Reference C", "2.1 V", "-3.0 s", "72 Hz"]],
         order=[1, 2, 0], cosmetic=[("Reference A", "Voltage", "−8.1 V"), ("Reference A", "Time", "5µs"),
                                   ("Reference A", "Frequency", "1250.00 Hz"),
                                   ("Reference B", "Frequency", "0.002 Hz"), ("Reference C", "Time", "−3.0 s")],
         reword=True, edits=[]),
    dict(name="05-swap", description="Same value sequence, two values now belong to different named rows",
         number="5", title="Sensor readings at steady state", style="grid",
         headers=["Station", "Reading", "Unit"],
         rows=[["North", "5.1", "V"], ["South", "9.2", "V"], ["West", "4.8", "V"]],
         order=[1, 0, 2], edits=[("North", "Reading", "9.2", ["number"]), ("South", "Reading", "5.1", ["number"])]),
    dict(name="06-unruled-stress", description="Unruled table with a known lost minus sign",
         number="6", title="Unruled results extract", style="unruled",
         headers=["Batch", "Shift", "Duration"],
         rows=[["One", "−4.0", "42 s"], ["Two", "2.2", "19 s"], ["Three", "0.1", "2 s"]],
         edits=[("One", "Shift", "4.0", ["sign"])]),
]


def register_fonts():
    directory = Path(reportlab.__file__).parent / "fonts"
    pdfmetrics.registerFont(TTFont("Fixture", directory / "Vera.ttf"))
    pdfmetrics.registerFont(TTFont("FixtureBold", directory / "VeraBd.ttf"))


def draw_heading(pdf, heading, paragraph):
    pdf.setFillColorRGB(0.11, 0.18, 0.24)
    pdf.setFont("Times-Bold", 25)
    pdf.drawString(58, 730, heading)
    pdf.setFillColorRGB(0.23, 0.30, 0.36)
    pdf.setFont("Times-Roman", 12)
    for idx, line in enumerate(textwrap.wrap(paragraph, width=93)):
        pdf.drawString(58, 696 - 16 * idx, line)


def draw_footer(pdf):
    pdf.setStrokeColorRGB(0.8, 0.82, 0.83)
    pdf.line(58, 50, 554, 50)
    pdf.setFont("Times-Roman", 9)
    pdf.drawString(58, 34, "PaperProof benchmark • Synthetic research data")
    pdf.drawRightString(554, 34, str(pdf.getPageNumber()))


def draw_pdf(path, case, revision):
    pdf = canvas.Canvas(str(path), pagesize=PAGE_SIZE, invariant=1)
    pdf.setTitle(case["title"])
    pdf.setAuthor("PaperProof benchmark")
    heading = "Experimental results"
    paragraph = ("The measurements below are reported at steady state. "
                 "The corresponding run protocols were held fixed across all reported samples.")
    if revision and case.get("reword"):
        paragraph = ("We summarize readings taken after the instruments stabilized. The reference "
                     "measurements used the same run protocols in each trial.")
    if revision and case.get("new_page") == 2:
        draw_heading(pdf, "Supplementary material", "This page provides context for the revised supplement. "
                     "The site-level measurements appear on the following results page.")
        draw_footer(pdf)
        pdf.showPage()
    draw_heading(pdf, heading, paragraph)

    headers = case["headers"].copy()
    rows = [row.copy() for row in case["rows"]]
    if revision:
        for label, column, text, *_ in [*case["edits"], *case.get("cosmetic", [])]:
            index = case["headers"].index(column)
            if label is None:
                headers[index] = text
            else:
                next(row for row in rows if row[0] == label)[index] = text
        rows = [rows[index] for index in case.get("order", range(len(rows)))]
    columns = case.get("columns", list(range(len(headers)))) if revision else list(range(len(headers)))
    style = case.get("new_style", case["style"]) if revision else case["style"]
    y = case.get("new_y", 613) if revision else 613
    left, width, height = 58, 496, 26
    col_width = width / len(headers)
    pdf.setFillColorRGB(0.11, 0.18, 0.24)
    pdf.setFont("FixtureBold", 11)
    pdf.drawString(left, y + 13, f'Table {case["number"]}. {case["title"]}')

    printed = {}
    for row_index, values in enumerate([headers, *rows]):
        font = "FixtureBold" if not row_index else "Fixture"
        pdf.setFont(font, 10)
        baseline = y - height * row_index - 17
        for visible, original in enumerate(columns):
            text = values[original]
            start = left + col_width * visible + 9
            if style == "booktabs" and original > 0 and row_index:
                start = left + col_width * (visible + 1) - 9 - pdfmetrics.stringWidth(text, font, 10)
            pdf.drawString(start, baseline, text)
            printed[(None if not row_index else values[0], case["headers"][original])] = dict(
                text=text, page=pdf.getPageNumber(),
                bbox=[start, PAGE_SIZE[1] - baseline - 8, start + pdfmetrics.stringWidth(text, font, 10),
                      PAGE_SIZE[1] - baseline + 2])

    pdf.setStrokeColorRGB(0.46, 0.51, 0.56)
    if style == "grid":
        pdf.setLineWidth(0.5)
        for index in range(len(headers) + 1):
            x = left + col_width * index
            pdf.line(x, y, x, y - (len(rows) + 1) * height)
        rules = range(len(rows) + 2)
    else:
        rules = (0, 1, len(rows) + 1) if style == "booktabs" else ()
    for index in rules:
        pdf.setLineWidth(0.8 if index in (0, len(rows) + 1) else 0.35)
        pdf.line(left, y - index * height, left + width, y - index * height)

    pdf.setFont("Times-Italic", 10)
    pdf.drawString(left, y - height * (len(rows) + 1) - 19, "Conditions remained constant unless indicated in the table.")
    draw_footer(pdf)
    pdf.save()
    return printed


def main():
    register_fonts()
    answer = []
    for case in CASES:
        directory = ROOT / case["name"]
        directory.mkdir(parents=True, exist_ok=True)
        old = draw_pdf(directory / "author.pdf", case, False)
        new = draw_pdf(directory / "proof.pdf", case, True)
        expected = []
        for row, column, _, kinds in case["edits"]:
            label = column.split(" (")[0] if row is None else column
            expected.append(dict(table=case["number"], row=row, column=label, kinds=kinds,
                                 old=old[row, column], new=new[row, column]))
        answer.append(dict(name=case["name"], description=case["description"], expected=expected,
                           outside_scope=case.get("outside_scope", False)))
    (ROOT / "ground_truth.json").write_text(json.dumps(answer, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
