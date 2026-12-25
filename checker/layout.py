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
_BROKEN_WORD = re.compile(r"[^\W_][-\u2010\u00ad]\s*$")

# A line shorter than this is more likely a label or heading than a full line of text.
_MIN_FULL_LINE = 30


def separate_paragraphs(text: str) -> str:
    """Add blank lines to plain text where a line break is not a wrap."""
    text = re.sub("[\u2028\x0b\x85]", "\n", text)
    text = re.sub("[\u2029\f]", "\n\n", text)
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
    if re.match(r"\s*#+\s", prev):  # Markdown heading
        return False
    if _BROKEN_WORD.search(prev) and line.lstrip()[:1].isalnum():
        return True  # "USB-" / "C. Then" is not a list item
    if _LIST_MARKER.match(line):
        return False
    if _FIELD.match(prev) and _FIELD.match(line):
        return False
    # A new item or sentence rarely starts in lower case. Before a capital or a digit,
    # the previous line must be so full that the next word did not fit.
    return line.lstrip()[:1].islower() or prev_is_full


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
    drawn_bullet: bool = False


def pdf_page_text(page) -> str:
    """Text of a pdfplumber page, with a blank line between separate blocks of text."""
    vertical = [e for e in page.edges if e["orientation"] == "v"]
    rules = _horizontal_rules(page, vertical)
    lines = _page_lines(page, vertical)
    shapes = [*page.curves, *page.rects, *page.images]
    for line in lines:
        line.drawn_bullet = any(
            _is_bullet(shape, line) and not any(_is_same_icon(shape, other) for other in shapes)
            for shape in shapes
        )

    above, below = {}, {}
    for i, line in enumerate(lines):
        j = _line_above(lines, i)
        if j is not None:
            above[i] = j
            if j not in below or (lines[i].bottom, -_overlap(lines[i], lines[j])) < (
                lines[below[j]].bottom, -_overlap(lines[below[j]], lines[j])
            ):
                below[j] = i

    blocks = []
    block_of = {}
    for i, line in enumerate(lines):
        j = above.get(i)
        if j is not None and below[j] == i and _is_wrap(
            lines, block_of[j], i, below.get(i), rules
        ):
            block_of[i] = block_of[j]
            block_of[i].append(i)
        else:
            block_of[i] = [i]
            blocks.append(block_of[i])
    return "\n\n".join("\n".join(lines[i].text for i in block) for block in blocks)


def _line_above(lines, i) -> int | None:
    """The nearest line above that shares some width. `lines` is sorted by position."""
    best = None
    for j in range(i - 1, -1, -1):
        if best is not None and lines[j].bottom < lines[best].bottom:
            break
        overlap = _overlap(lines[j], lines[i])
        if overlap and lines[j].bottom < lines[i].bottom - 1:
            if best is None or overlap >= _overlap(lines[best], lines[i]):
                best = j
    return best


def _page_lines(page, vertical) -> list[_Line]:
    from pdfplumber.utils import cluster_objects

    rows = cluster_objects(page.extract_words(return_chars=True), "top", 3)
    cell_starts = []  # for each row, the words after a wide gap
    for row in rows:
        row.sort(key=lambda w: w["x0"])
        height = row[0]["bottom"] - row[0]["top"]
        cell_starts.append(
            [row[0]] + [b for a, b in zip(row, row[1:]) if b["x0"] - a["x1"] > height]
        )

    lines = []
    for n, row in enumerate(rows):
        size = median(c["size"] for w in row for c in w["chars"])
        gaps = [b["x0"] - a["x1"] for a, b in zip(row, row[1:])]
        parts = [[row[0]]]
        for i, (a, b, gap) in enumerate(zip(row, row[1:], gaps)):
            # Wide gaps are normal in a justified line, but there they are all about equal.
            others = gaps[:i] + gaps[i + 1:]
            wide = bool(others) and gap > 1.5 * size and gap > 2 * median(others)
            # If all gaps are equal or there is only one, it must be very wide, or the word must
            # line up with a row close by.
            wide = wide or gap > 6 * size or gap > 1.5 * size and any(
                abs(w["x0"] - b["x0"]) < 1 and 3 < abs(w["top"] - b["top"]) < 5 * size
                for starts in cell_starts[max(0, n - 5):n + 6] for w in starts
            )
            if wide and _is_justified(
                row, i, gaps, size, list(zip(rows, cell_starts))[n + 1:n + 3]
            ):
                wide = False
            if len(parts[-1]) == 1 and _LIST_MARKER.match(a["text"] + " x"):
                wide = False  # the space after a bullet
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


def _is_justified(row, i, gaps, size, next_rows) -> bool:
    """True if gap `i` is only stretched word space in a narrow justified column.

    In such a line the gaps are equal, and the first word of the next line would not fit.
    """
    first, last = i, i + 1
    while first > 0 and abs(gaps[first - 1] - gaps[i]) < 0.1 * gaps[i]:
        first -= 1
    while last < len(gaps) and abs(gaps[last] - gaps[i]) < 0.1 * gaps[i]:
        last += 1
    if last - first > 8:
        return False  # too many wide gaps for a line of text, so this is a table row
    # The space to the next column can be as wide by chance, so try each start and end.
    return any(
        _is_full(row[start:stop + 1], size, next_rows)
        for start in range(first, i + 1) for stop in range(i + 1, last + 1)
    )


def _is_full(words, size, next_rows) -> bool:
    """True if the first word below `words` would not fit after them with normal spaces."""
    start, end = words[0], words[-1]
    for row, starts in next_rows:
        below = next((w for w in starts if -1 < start["x0"] - w["x0"] < 3 * size), None)
        if below is None or not 0 < below["top"] - start["top"] < 3 * size:
            continue
        # In a table, a cell below starts at the same place. That can also happen by chance in
        # justified text, but then the next line of text ends at the same place too.
        line_ends = [a for a, b in zip(row, row[1:]) if b["x0"] - a["x1"] > size] + [row[-1]]
        if any(abs(w["x0"] - end["x0"]) < 1 < abs(w["x1"] - end["x1"]) for w in starts) and not any(
            abs(w["x1"] - end["x1"]) < 0.5 for w in line_ends
        ):
            return False
        width = sum(w["x1"] - w["x0"] + 0.36 * size for w in words) + below["x1"] - below["x0"]
        return width > end["x1"] - start["x0"]
    return False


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


def _horizontal_rules(page, vertical) -> list[tuple]:
    """Horizontal lines as (x0, x1, y, boxed). Pieces drawn end to end become one line."""
    from pdfplumber.utils import cluster_objects

    rules = []
    for level in cluster_objects([e for e in page.edges if e["orientation"] == "h"], "top", 1):
        level.sort(key=lambda e: e["x0"])
        for i, e in enumerate(level):
            if i and e["x0"] <= rules[-1][1] + 1:
                x0, x1, y = rules[-1]
                rules[-1] = (x0, max(x1, e["x1"]), y)
            else:
                rules.append((e["x0"], e["x1"], e["top"]))
    # An underline can be a thin rectangle, so only taller sides make a table cell.
    sides = [v for v in vertical if v["bottom"] - v["top"] > 5]
    return [
        (x0, x1, y, all(
            any(abs(v["x0"] - x) < 1.5 and v["top"] - 1.5 < y < v["bottom"] + 1.5 for v in sides)
            for x in (x0, x1)
        ))
        for x0, x1, y in rules
    ]


def _is_bullet(shape, line: _Line) -> bool:
    """True for a small dot, square or picture just to the left of the line."""
    width, height = shape["x1"] - shape["x0"], shape["bottom"] - shape["top"]
    return (
        0.1 * line.size < min(width, height) and max(width, height) < line.size
        and -1 < line.x0 - shape["x1"] < 3 * line.size
        and line.top < (shape["top"] + shape["bottom"]) / 2 < line.bottom
    )


def _is_same_icon(shape, other) -> bool:
    """True if a small shape is only one part of a drawing, as in a recycling symbol."""
    near = (
        other["x0"] < shape["x1"] + 2 and other["x1"] > shape["x0"] - 2
        and other["top"] < shape["bottom"] + 2 and other["bottom"] > shape["top"] - 2
    )
    # The same dot can be drawn twice, and a shaded area behind the text is much wider.
    same = abs(other["x0"] - shape["x0"]) < 1 and abs(other["bottom"] - shape["bottom"]) < 1
    return near and not same and other["x1"] - other["x0"] < 100


def _same_size(a: _Line, b: _Line) -> bool:
    """True if the lines share a font size. Inline code can make one line differ on average."""
    return any(abs(x - y) <= 0.08 * x for x in a.sizes for y in b.sizes)


def _overlap(a: _Line, b: _Line) -> float:
    return max(0.0, min(a.x1, b.x1) - max(a.x0, b.x0))


def _is_wrap(lines, block, i, following, rules) -> bool:
    """Judge from the layout whether line `i` continues `block`, the text right above it."""
    prev, line = lines[block[-1]], lines[i]
    leading = line.bottom - prev.bottom
    size = max(prev.size, line.size)

    if line.drawn_bullet or not _same_size(prev, line) or leading > 3 * size:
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
    for x0, x1, y, boxed in rules:
        if prev.bottom - 0.3 * size < y < line.bottom - 0.5 * size:
            covers = x0 < prev.x0 + 1 and x1 > prev.x1 - 1
            if covers and (boxed or x1 - x0 > prev.x1 - prev.x0 + 3):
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
