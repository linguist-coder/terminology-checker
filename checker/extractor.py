"""Text extraction from PDF, Word, and plain text files."""

import csv
from pathlib import Path
from dataclasses import dataclass

from .layout import pdf_page_text, separate_paragraphs


@dataclass
class GlossaryEntry:
    wrong_term: str
    correct_term: str
    notes: str


def extract_text(file_path: str | Path) -> str:
    """Return the text. A single newline is a line wrap, a blank line is a real break."""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return _extract_pdf(path)
    elif suffix == ".docx":
        return _extract_docx(path)
    elif suffix == ".doc":
        raise ValueError("The old .doc format is not supported. Save the file as .docx in Word and try again.")
    elif suffix == ".txt":
        return separate_paragraphs(path.read_text(encoding="utf-8"))
    else:
        raise ValueError(f"Unsupported file type: {suffix}")


def _extract_pdf(path: Path) -> str:
    import pdfplumber

    pages = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            text = pdf_page_text(page)
            if text:
                pages.append(text)
    return "\n\n".join(pages)


def _extract_docx(path: Path) -> str:
    from docx import Document
    from docx.text.paragraph import Paragraph

    doc = Document(path)
    paragraphs = (Paragraph(p, doc).text for p in _iter_docx_paragraphs(doc.element.body))
    # A blank line keeps paragraphs and table cells apart when text is split into sentences.
    return "\n\n".join(separate_paragraphs(text) for text in paragraphs if text.strip())


def _iter_docx_paragraphs(container):
    """Yield paragraph elements in document order, including tables and content controls.

    Walking the XML visits each cell once. python-docx's row.cells repeats merged cells.
    """
    from docx.oxml.ns import qn

    for child in container.iterchildren():
        if child.tag == qn("w:p"):
            yield child
        elif child.tag == qn("w:tc"):
            # Word does not display text in the continuation of a vertically merged cell.
            if child.vMerge != "continue":
                yield from _iter_docx_paragraphs(child)
        elif child.tag == qn("w:sdt"):
            # An automatic table of contents only repeats the headings.
            gallery = child.find(f"{qn('w:sdtPr')}/{qn('w:docPartObj')}/{qn('w:docPartGallery')}")
            if gallery is None or gallery.get(qn("w:val")) != "Table of Contents":
                yield from _iter_docx_paragraphs(child)
        elif child.tag in (qn("w:tbl"), qn("w:tr"), qn("w:sdtContent"), qn("w:customXml")):
            yield from _iter_docx_paragraphs(child)


def load_glossary(csv_path: str | Path) -> list[GlossaryEntry]:
    """Load glossary rows. Raises ValueError if there is no term to check."""
    entries = []
    # utf-8-sig also reads files that start with a byte order mark (Excel's "CSV UTF-8").
    with open(csv_path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames or []
        if "wrong_term" not in columns:
            raise ValueError(
                "The glossary has no 'wrong_term' column. "
                f"Columns found: {', '.join(columns) or 'none'}. "
                "Use a comma-separated file with the header: wrong_term,correct_term,notes"
            )
        for row in reader:
            wrong = (row.get("wrong_term") or "").strip()
            if wrong:
                entries.append(GlossaryEntry(
                    wrong_term=wrong,
                    correct_term=(row.get("correct_term") or "").strip(),
                    notes=(row.get("notes") or "").strip(),
                ))
    if not entries:
        raise ValueError("The glossary has no terms: every 'wrong_term' cell is empty.")
    return entries
