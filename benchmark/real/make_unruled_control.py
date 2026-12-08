"""Remove vector marks on the audited LiveBench pages for a labelled control."""

from pathlib import Path

import pdfplumber
from pypdf import PdfWriter


HERE = Path(__file__).resolve().parent
PAINT_OPERATORS = {b"S", b"s", b"f", b"F", b"f*", b"B", b"B*", b"b", b"b*"}


def remove_rules(source, target, page_number):
    writer = PdfWriter(clone_from=source)
    page = writer.pages[page_number - 1]
    stream = page.get_contents()
    assert stream is not None
    stream.operations = [([], b"n") if operator in PAINT_OPERATORS else (operand, operator)
                         for operand, operator in stream.operations]
    page.replace_contents(stream)
    writer.write(target)
    with pdfplumber.open(source) as old, pdfplumber.open(target) as new:
        before, after = old.pages[page_number - 1], new.pages[page_number - 1]
        assert before.horizontal_edges and not after.horizontal_edges, target
        assert before.extract_words() == after.extract_words(), target
        print(f"{target.name} page {page_number}: {len(before.horizontal_edges)} horizontal edges → 0, exact text and geometry")


if __name__ == "__main__":
    for version, page in ((1, 7), (2, 6)):
        original = HERE / "pdfs" / f"2406.19314v{version}.pdf"
        derived = original.with_name(f"2406.19314v{version}-unruled-control.pdf")
        remove_rules(original, derived, page)
