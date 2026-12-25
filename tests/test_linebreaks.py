"""Terms split by a line wrap, and neighbouring lines that do not belong together."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from checker.extractor import GlossaryEntry, extract_text
from checker.layout import pdf_page_text
from checker.matcher import find_matches

LINEBREAKS = Path(__file__).resolve().parent / "linebreaks"


class DocumentSetTests(unittest.TestCase):
    """The documents and expected counts were written without knowledge of the code.

    set1 was used during development. set2 was first run after that.
    """

    # Where the checker differs from cases.json on purpose.
    KNOWN_DIFFERENCES = {
        # A capital after a short line looks the same as a new label, so these are missed.
        ("f14_caption", "USB Port"): 0,
        ("f23_centered", "Quick Start Guide"): 0,
        # "printer" is also reported in an unbroken "network-printer".
        ("r47_compound", "printer"): 1,
    }

    def test_document_sets(self):
        checked = 0
        for folder in ("set1", "set2"):
            cases = json.loads((LINEBREAKS / folder / "cases.json").read_text(encoding="utf-8"))
            for case in cases:
                if case["group"] == "undecidable":
                    continue
                text = extract_text(LINEBREAKS / folder / case["file"])
                for term, count in case["terms"].items():
                    count = self.KNOWN_DIFFERENCES.get((case["id"], term), count)
                    with self.subTest(case=case["id"], term=term):
                        found = find_matches(text, [GlossaryEntry(term, "x", "")])
                        self.assertEqual(len(found), count, case["why"])
                        self.assertFalse(any("\n" in m.context for m in found))
                    checked += 1
        self.assertGreater(checked, 100)


class TextTests(unittest.TestCase):
    def _contexts(self, term, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "doc.txt"
            path.write_text(text, encoding="utf-8")
            return [m.context for m in find_matches(extract_text(path), [GlossaryEntry(term, "x", "")])]

    def test_context_is_one_readable_line(self):
        self.assertEqual(
            self._contexts("prior to", "Save the file prior\n  to closing the window.\n"),
            ["Save the file prior to closing the window."])
        # The hyphen stays, because it may belong to the word.
        self.assertEqual(
            self._contexts("utilise", "Both workstations utili-\nse the same port.\n"),
            ["Both workstations utili-se the same port."])

    def test_only_a_wrap_counts_as_a_space(self):
        self.assertEqual(self._contexts("status code", "Device status\tcode history\n"), [])
        self.assertEqual(self._contexts("status code", "Device status\n\ncode history\n"), [])
        self.assertEqual(self._contexts("email", "Send an e-\nmail to the office.\n"), [])

    def test_rest_of_a_broken_word_is_not_a_term(self):
        self.assertEqual(self._contexts("view", "Open the print pre-\nview first.\n"), [])
        self.assertEqual(len(self._contexts("view", "Open the print\nview first.\n")), 1)
        self.assertEqual(len(self._contexts("printer", "a network-printer driver\n")), 1)


class PdfLayoutTests(unittest.TestCase):
    def _page_text(self, rows, edges=()):
        """`rows` maps the top of each 10 pt line to its words as (text, x0, x1)."""
        words = [
            {"text": text, "x0": x0, "x1": x1, "top": top, "bottom": top + 10,
             "chars": [{"size": 10, "fontname": "Helvetica", "bottom": top + 10}]}
            for top, row in rows.items() for text, x0, x1 in row
        ]
        return pdf_page_text(SimpleNamespace(edges=list(edges), extract_words=lambda **_: words))

    def test_columns_with_one_gap_per_line(self):
        self.assertEqual(
            self._page_text({
                100: [("Mode", 50, 75), ("network", 300, 335)],
                114: [("printer", 50, 78), ("ready", 300, 325)],
            }),
            "Mode\nprinter\n\nnetwork\nready")
        self.assertEqual(
            self._page_text({100: [("Device", 50, 80), ("status", 83, 110), ("Code", 300, 324)]}),
            "Device status\n\nCode")

    def test_rule_between_two_lines(self):
        rows = {100: [("network", 50, 85)], 116: [("printer", 50, 78)]}
        rule = {"orientation": "h", "x0": 50, "x1": 250, "top": 113, "bottom": 113}
        underline = {**rule, "x1": 85}
        self.assertEqual(self._page_text(rows, [rule]), "network\n\nprinter")
        self.assertEqual(self._page_text(rows, [underline]), "network\nprinter")

    def test_list_number_joined_to_its_text(self):
        """A no-break space after the number makes one word of the whole line."""
        self.assertEqual(
            self._page_text({100: [("1.\u00a0Open", 50, 80)], 112: [("Close", 50, 75)]}),
            "1.\u00a0Open\n\nClose")

    def test_inline_code_box_does_not_split_a_line(self):
        """Code on a shaded box has vertical edges, but it is not a table cell."""
        words = [("Copy", 50, 75), ("it", 78, 84), ("into", 92, 112), ("the", 120, 135)]
        edges = [
            {"orientation": "v", "x0": x, "x1": x, "top": 98, "bottom": 112} for x in (89, 115)
        ]
        self.assertEqual(self._page_text({100: words}, edges), "Copy it into the")


if __name__ == "__main__":
    unittest.main()
