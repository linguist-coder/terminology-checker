"""Terms split by a line wrap, and neighbouring lines that do not belong together."""

import json
import tempfile
import time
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

    def test_hyphen_inside_a_term(self):
        for term, text in (
            ("8-bit", "Switch to 8-\nbit mode."),
            ("UTF-8", "Save as UTF-\n8 without a BOM."),
            ("e\u2010mail", "Use e\u2010\nmail."),
            ("USB-C", "Connect via USB-\nC. Then reboot."),
            ("end-to-end", "Use end-\nto-end encryption."),
        ):
            with self.subTest(term=term):
                contexts = self._contexts(term, text)
                self.assertEqual(len(contexts), 1)
                self.assertIn(term, contexts[0])

    def test_hyphen_before_and_or(self):
        text = "Run pre-\nand/or post-installation checks.\n"
        self.assertEqual(self._contexts("and/or", text), ["Run pre- and/or post-installation checks."])

        for term in ("versus", "vs.", "through", "rather than", "instead of", "along with", "in",
                     "against", "followed by", "compared with"):
            self.assertEqual(len(self._contexts(term, f"Compare pre-\n{term} post-release data.\n")), 1)
        self.assertEqual(self._contexts("alias", "Check the ali-\nas first.\n"), ["Check the ali-as first."])
        text = "Run the pre-\nas well as the post-installation tests.\n"
        self.assertEqual(len(self._contexts("as well as", text)), 1)

        for term, text in (
            ("against", "Compare pre-\nagainst post-installation results."),
            ("2-in.", "Install the 2-\nin. pipe."),
        ):
            joined = text.replace("\n", " " if term == "against" else "")
            self.assertTrue(joined.startswith(self._contexts(term, text)[0]))
        text = "Make sure you use single-\nor double-sided printing.\n"
        self.assertEqual(
            self._contexts("make sure", text), ["Make sure you use single- or double-sided printing."])

    def test_soft_hyphen(self):
        self.assertEqual(len(self._contexts("email", "Open the e\u00ad\nmail attachment.")), 1)
        self.assertEqual(len(self._contexts("antivirus", "Check the anti\u00ad\nvirus software.")), 1)
        self.assertEqual(self._contexts("virus", "Check the anti\u00ad\nvirus software."), [])

    def test_line_separator_in_context(self):
        self.assertEqual(
            self._contexts("click on", "Click on the button\u2028to continue."),
            ["Click on the button to continue."])
        self.assertEqual(len(self._contexts("preview", "Select the print pre-\u2028view.")), 1)

    def test_number_sign_is_not_a_heading(self):
        self.assertEqual(len(self._contexts("preview", "#1: Check the print pre-\nview first.")), 1)

    def test_separate_lines_of_plain_text(self):
        # Without the check for each kind of line, these would be joined.
        self.assertEqual(self._contexts("network printer", "# Set up the network\nprinter cable\n"), [])
        self.assertEqual(self._contexts("network printer", "Type: network\nprinter model: X2\n"), [])
        self.assertEqual(
            self._contexts("cable", "- Open the settings and select the output\n- Connect the cable\n"),
            ["- Connect the cable"])

    def test_long_input_is_fast(self):
        start = time.perf_counter()
        spaces = [GlossaryEntry("word  " * 40 + "end", "x", ""), GlossaryEntry("a" * 8000, "x", "")]
        self.assertEqual(find_matches("word \n " * 40 + "bad", spaces), [])
        tabs = [GlossaryEntry("word-\t " * 40 + "end", "x", "")]
        self.assertEqual(find_matches("word-\t \n \t " * 40 + "bad", tabs), [])
        cell = [GlossaryEntry("word\n" * 40 + "end", "x", "")]
        self.assertEqual(find_matches("word\n" * 40 + "bad", cell), [])
        found = find_matches("run\n" + "use " * 60000, [GlossaryEntry("use", "x", "")])
        self.assertEqual(len(found), 60000)
        self.assertLess(time.perf_counter() - start, 5)

    def test_rest_of_a_broken_word_before_another_hyphen(self):
        text = "Use the print pre-\nview to check the pre-printed form.\n"
        self.assertEqual(self._contexts("view", text), [])
        self.assertEqual(len(self._contexts("preview", text)), 1)
        text = "The chart shows pre-\ncompared with post-\ntreatment values.\n"
        self.assertEqual(
            self._contexts("compared with", text),
            ["The chart shows pre- compared with post-treatment values."])

    def test_rest_of_a_broken_word_is_not_a_term(self):
        self.assertEqual(self._contexts("view", "Open the print pre-\nview first.\n"), [])
        self.assertEqual(self._contexts("due", "Review all over-\ndue invoices.\n"), [])
        self.assertEqual(self._contexts("view", "Open the pre-" + " " * 50 + "\nview first.\n"), [])
        self.assertEqual(len(self._contexts("view", "Open the print\nview first.\n")), 1)
        self.assertEqual(len(self._contexts("printer", "a network-printer driver\n")), 1)


class PdfLayoutTests(unittest.TestCase):
    def _page_text(self, rows, edges=(), curves=()):
        """`rows` maps the top of each 10 pt line to its words as (text, x0, x1)."""
        words = [
            {"text": text, "x0": x0, "x1": x1, "top": top, "bottom": top + 10,
             "chars": [{"size": 10, "fontname": "Helvetica", "bottom": top + 10}]}
            for top, row in rows.items() for text, x0, x1 in row
        ]
        return pdf_page_text(SimpleNamespace(
            edges=list(edges), curves=list(curves), rects=[], images=[], extract_words=lambda **_: words))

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

    def test_several_cells_with_equal_gaps(self):
        row = [("network", 50, 85), ("printer", 200, 228), ("status", 350, 377)]
        self.assertEqual(self._page_text({100: row}), "network\n\nprinter\n\nstatus")

    def test_two_words_in_a_narrow_justified_column(self):
        self.assertEqual(
            self._page_text({100: [("prior", 50, 70), ("to", 101, 110)], 112: [("installation.", 50, 102)]}),
            "prior to\ninstallation.")
        # "to" ends two lines at the right edge. That is not a second column.
        self.assertEqual(
            self._page_text({
                100: [("In", 50, 58), ("order", 87, 111), ("to", 142, 151)],
                112: [("accommodate", 50, 113)],
                124: [("changes", 50, 87), ("to", 142, 151)],
                136: [("authentication", 50, 112)],
            }),
            "In order to\naccommodate\nchanges to\nauthentication")
        self.assertEqual(
            self._page_text({
                100: [("the", 50, 64), ("configuration", 79, 136), ("in", 151, 159), ("a", 174, 180)],
                112: [("responsible", 50, 101), ("for", 168, 180)],
                124: [("authentication.", 50, 115)],
            }),
            "the configuration in a\nresponsible for\nauthentication.")

    def test_justified_text_beside_other_text(self):
        """A step number on the left and a second column on the right"""
        self.assertEqual(
            self._page_text({
                100: [("1.", 50, 58), ("Prior", 65, 86), ("to", 151, 160),
                      ("See", 200, 217), ("page", 220, 242)],
                112: [("authentication,", 65, 130), ("20", 200, 211)],
            }),
            "1. Prior to\nauthentication,\n\nSee page\n\n20")

        # The space between the columns is as wide as the stretched word space.
        self.assertIn("In order to", self._page_text({
            100: [("Go", 50, 63), ("to", 66, 75), ("the", 78, 92), ("next", 112, 130),
                  ("In", 150, 158), ("order", 178, 202), ("to", 222, 230)],
            112: [("page", 50, 72), ("for", 82, 94), ("more", 107, 130), ("authenticate", 150, 205),
                  ("the", 216, 230)],
        }))

    def test_word_below_starts_at_the_same_place(self):
        self.assertEqual(
            self._page_text({
                100: [("Access", 50, 82), ("permissions", 105.7, 159)],
                112: [("determine", 50, 93), ("which", 105.1, 129), ("files", 141, 159)],
            }),
            "Access permissions\ndetermine which files")

    def test_word_ends_at_the_same_place_in_a_table(self):
        self.assertIn("Network\nprinter", self._page_text({
            100: [("Network", 50, 86), ("Settings", 120, 156.1)],
            112: [("printer", 50, 80), ("Self", 120, 137), ("test", 140, 156.1), ("results", 159, 188)],
        }))

    def test_settings_table(self):
        text = self._page_text({
            100: [("Power", 50, 79), ("On", 120, 133)],
            112: [("Wi-Fi", 50, 73), ("Off", 120, 133.4)],
            124: [("Bluetooth", 50, 93), ("On", 120, 133)],
        })
        self.assertNotIn("Power On", text)

    def test_two_narrow_columns(self):
        self.assertEqual(
            self._page_text({
                100: [("Power", 50, 79), ("On", 120, 133)],
                112: [("Encryption", 50, 99), ("Enabled", 120, 157)],
            }),
            "Power\n\nOn\n\nEncryption\n\nEnabled")

    def test_three_narrow_columns(self):
        self.assertEqual(
            self._page_text({
                100: [("network", 54, 89), ("factory", 120, 152), ("manual", 186, 217)],
                112: [("printer", 54, 82), ("default", 120, 149), ("setup", 186, 211)],
            }),
            "network\nprinter\n\nfactory\ndefault\n\nmanual\nsetup")

    def test_vertical_rule_between_cells(self):
        words = {100: [("network", 50, 85), ("printer", 98, 126)]}
        rule = {"orientation": "v", "x0": 91, "x1": 91, "top": 95, "bottom": 115}
        self.assertEqual(self._page_text(words), "network printer")
        self.assertEqual(self._page_text(words, [rule]), "network\n\nprinter")

    def test_bullets(self):
        first, second = "Open Settings and select Audio output", "Tray selection"
        rows = {100: [(first, 60, 240)], 112: [(second, 60, 125)]}
        dots = [{"x0": 50, "x1": 53, "top": top + 4, "bottom": top + 7} for top in rows]
        self.assertEqual(self._page_text(rows), f"{first}\n{second}")
        self.assertEqual(self._page_text(rows, curves=dots), f"{first}\n\n{second}")
        # Parts of an icon next to a paragraph are not bullets.
        icon = [*dots, {"x0": 30, "x1": 52, "top": 95, "bottom": 125}]
        self.assertEqual(self._page_text(rows, curves=icon), f"{first}\n{second}")
        # A bullet character far from its text
        rows = {top: [("\u2022", 20, 24), *row] for top, row in rows.items()}
        self.assertEqual(self._page_text(rows), f"\u2022 {first}\n\n\u2022 {second}")

    def test_rule_in_pieces_or_with_sides(self):
        rows = {100: [("network", 50, 85)], 116: [("printer", 50, 78)]}
        h = {"orientation": "h", "top": 113, "bottom": 113}
        pieces = [{**h, "x0": 45, "x1": 80}, {**h, "x0": 80, "x1": 149}]
        self.assertEqual(self._page_text(rows, pieces), "network\n\nprinter")
        uneven = [{**h, "x0": 80, "x1": 149, "top": 112.5}, {**h, "x0": 45, "x1": 80}]
        self.assertEqual(self._page_text(rows, uneven), "network\n\nprinter")
        rule = {**h, "x0": 49, "x1": 86}
        sides = [{"orientation": "v", "x0": x, "x1": x, "top": 97, "bottom": 130} for x in (49, 86)]
        self.assertEqual(self._page_text(rows, [rule]), "network\nprinter")
        self.assertEqual(self._page_text(rows, [rule, *sides]), "network\n\nprinter")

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
