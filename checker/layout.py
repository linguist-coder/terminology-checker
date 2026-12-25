"""Decide which line breaks are only line wraps.

Both functions return text in which a single newline is a wrap inside one paragraph,
list item or cell, and a blank line separates everything else. When the layout does
not show clearly that two lines belong together, they are kept apart.
"""

import re
from dataclasses import dataclass
from statistics import median

_LIST_MARKER = re.compile(r"\s*(?:[-*+•◦‣▪●○■□–—·]|\(?(?:\d{1,3}|[A-Za-z])[.)])\s+\S")
_FIELD = re.compile(r"\s*\w[\w /-]{0,40}:(?:\s|$)")
_BROKEN_WORD = re.compile(r"[^\W\d_][-\u2010\u00ad]\s*$")

# A line shorter than this is more likely a label or heading than a full line of text.
_MIN_FULL_LINE = 30


def separate_paragraphs(text: str) -> str:
    """Add blank lines to plain text where a line break is not a wrap."""
    out = []
    for block in re.split(r"\n[^\S\n]*\n", text):
        lines = block.split("\n")
        width = max(len(line.rstrip()) for line in lines)
        for i, line in enumerate(lines):
            if i:
                prev = lines[i - 1].rstrip()
                first_word = (line.split() or [""])[0]
                full = len(prev) >= _MIN_FULL_LINE and len(prev) + 1 + len(first_word) > width
                out.append("\n" if _reads_on(prev, line, full) else "\n\n")
            out.append(line)
        out.append("\n\n")
    return "".join(out[:-1])


def _reads_on(prev: str, line: str, prev_is_full: bool) -> bool:
    """Judge from the wording whether `line` continues the text of `prev`."""
    if _LIST_MARKER.match(line) or prev.lstrip().startswith("#"):
        return False
    if _FIELD.match(prev) and _FIELD.match(line):
        return False
    # A new item or sentence rarely starts in lower case. Before a capital or a digit,
    # the previous line must be so full that the next word did not fit.
    return line.lstrip()[:1].islower() or bool(_BROKEN_WORD.search(prev)) or prev_is_full


@dataclass
class _Line:
    """Part of a line on a PDF page. A table row or a two-column line has several parts."""
    words: list
    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    size: float
    sizes: set
    bold: bool


def pdf_page_text(page) -> str:
    """Text of a pdfplumber page, with a blank line between separate blocks of text."""
    vertical = [e for e in page.edges if e["orientation"] == "v"]
    horizontal = [e for e in page.edges if e["orientation"] == "h"]
    lines = _page_lines(page, vertical)

    above, below = {}, {}
    for i, line in enumerate(lines):
        candidates = [
            j for j, other in enumerate(lines)
            if other.bottom < line.bottom - 1 and _overlap(other, line)
        ]
        if candidates:
            above[i] = max(candidates, key=lambda j: (lines[j].bottom, _overlap(lines[j], line)))
            j = above[i]
            if j not in below or (lines[i].bottom, -_overlap(lines[i], lines[j])) < (
                lines[below[j]].bottom, -_overlap(lines[below[j]], lines[j])
            ):
                below[j] = i

    blocks = []
    block_of = {}
    for i, line in enumerate(lines):
        j = above.get(i)
        if j is not None and below[j] == i and _is_wrap(
            lines, block_of[j], i, below.get(i), horizontal
        ):
            block_of[i] = block_of[j]
            block_of[i].append(i)
        else:
            block_of[i] = [i]
            blocks.append(block_of[i])
    return "\n\n".join("\n".join(lines[i].text for i in block) for block in blocks)


def _page_lines(page, vertical) -> list[_Line]:
    from pdfplumber.utils import cluster_objects

    lines = []
    for row in cluster_objects(page.extract_words(return_chars=True), "top", 3):
        row.sort(key=lambda w: w["x0"])
        size = median(c["size"] for w in row for c in w["chars"])
        gaps = [b["x0"] - a["x1"] for a, b in zip(row, row[1:])]
        parts = [[row[0]]]
        for i, (a, b, gap) in enumerate(zip(row, row[1:], gaps)):
            # Wide gaps are normal in a justified line, but there they are all about equal.
            others = gaps[:i] + gaps[i + 1:]
            wide = gap > 1.5 * size and gap > 2 * median(others) if others else gap > 3 * size
            # The gap must be cell padding. Inline code can have a box with vertical edges too.
            ruled = gap > size and any(
                a["x1"] - 1 <= e["x0"] <= b["x0"] + 1 and e["top"] < a["bottom"] and e["bottom"] > a["top"]
                for e in vertical
            )
            if wide or ruled:
                parts.append([])
            parts[-1].append(b)
        lines.extend(_make_line(part) for part in parts)
    return sorted(lines, key=lambda line: (line.bottom, line.x0))


def _make_line(words) -> _Line:
    chars = [c for w in words for c in w["chars"]]
    return _Line(
        words=words,
        text=" ".join(w["text"] for w in words),
        x0=words[0]["x0"],
        x1=max(w["x1"] for w in words),
        top=min(w["top"] for w in words),
        bottom=median(c["bottom"] for c in chars),
        size=median(c["size"] for c in chars),
        sizes={median(c["size"] for c in w["chars"]) for w in words},
        bold=all(re.search("bold|black|heavy", c["fontname"], re.I) for c in chars),
    )


def _same_size(a: _Line, b: _Line) -> bool:
    """True if the lines share a font size. Inline code can make one line differ on average."""
    return any(abs(x - y) <= 0.08 * x for x in a.sizes for y in b.sizes)


def _overlap(a: _Line, b: _Line) -> float:
    return max(0.0, min(a.x1, b.x1) - max(a.x0, b.x0))


def _is_wrap(lines, block, i, following, horizontal) -> bool:
    """Judge from the layout whether line `i` continues `block`, the text right above it."""
    prev, line = lines[block[-1]], lines[i]
    leading = line.bottom - prev.bottom
    size = max(prev.size, line.size)

    if not _same_size(prev, line) or leading > 3 * size:
        return False
    # The space above must match the line spacing inside the paragraph.
    if len(block) > 1:
        spacing = prev.bottom - lines[block[-2]].bottom
    elif following is not None and _same_size(line, lines[following]):
        spacing = lines[following].bottom - line.bottom
    else:
        spacing = leading
    if leading > 1.15 * spacing:
        return False
    # Wide spacing is only trusted if it is even and the text goes on in lower case.
    if leading > 2.1 * size and not (
        (len(block) > 1 or following is not None) and line.text[:1].islower()
    ):
        return False
    # A ruled line or the edge of a shaded row. An underline is not wider than its text.
    for e in horizontal:
        if prev.bottom - 0.3 * size < e["top"] < line.bottom - 0.5 * size:
            covers = e["x0"] < prev.x0 + 1 and e["x1"] > prev.x1 - 1
            if covers and e["x1"] - e["x0"] > prev.x1 - prev.x0 + 3:
                return False

    if line.text[:1].islower() or _BROKEN_WORD.search(prev.text):
        return _reads_on(prev.text, line.text, False)

    # The line starts with a capital or a digit, so it may be a new item.
    if prev.bold != line.bold:
        return False
    if _LIST_MARKER.match(prev.text) and len(prev.words) > 1:
        aligned = abs(line.x0 - prev.words[1]["x0"]) < 0.5 * size
    elif len(block) == 1:
        aligned = line.x0 < prev.x0 + 0.5 * size  # the first line may be indented
    else:
        aligned = abs(line.x0 - prev.x0) < 0.5 * size
    column = [o.x1 for o in lines if abs(o.x0 - line.x0) < 3 * size and _overlap(o, line)]
    first_word = line.words[0]["x1"] - line.words[0]["x0"]
    full = (
        len(prev.text) >= _MIN_FULL_LINE
        and prev.x1 + 0.2 * size + first_word > max(column + [prev.x1])
    )
    return aligned and _reads_on(prev.text, line.text, full)
