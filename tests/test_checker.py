"""Automated tests. No API key or network access is needed.

Run from the repository root:
    python -m unittest discover -v
"""

import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pdfplumber
from docx import Document
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

import main
from checker import matcher
from checker.extractor import GlossaryEntry, extract_text, load_glossary
from checker.matcher import confirm_with_claude, find_matches
from checker.reporter import write_csv, write_text

DATA = Path(__file__).resolve().parent.parent / "data"


class TempDirTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)


class GlossaryTests(TempDirTest):
    ROWS = "wrong_term,correct_term,notes\nutilise,use,US spelling\n"

    def _write(self, text, encoding="utf-8"):
        path = self.dir / "glossary.csv"
        path.write_bytes(text.encode(encoding))
        return path

    def test_utf8_without_bom(self):
        self.assertEqual(
            load_glossary(self._write(self.ROWS)),
            [GlossaryEntry("utilise", "use", "US spelling")],
        )

    def test_utf8_with_bom(self):
        """Excel's "CSV UTF-8" format starts with a byte order mark."""
        self.assertEqual(
            load_glossary(self._write(self.ROWS, "utf-8-sig")),
            [GlossaryEntry("utilise", "use", "US spelling")],
        )

    def test_missing_column_is_an_error(self):
        path = self._write("term,replacement\nutilise,use\n")
        with self.assertRaisesRegex(ValueError, "wrong_term.*term, replacement"):
            load_glossary(path)

    def test_semicolon_separated_file_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "wrong_term"):
            load_glossary(self._write(self.ROWS.replace(",", ";")))

    def test_no_terms_is_an_error(self):
        for text in ("", "wrong_term,correct_term,notes\n", "wrong_term,correct_term\n,use\n"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                load_glossary(self._write(text))

    def test_row_without_notes(self):
        path = self._write("wrong_term,correct_term,notes\nutilise,use\n")
        self.assertEqual(load_glossary(path), [GlossaryEntry("utilise", "use", "")])


class DocxTests(TempDirTest):
    def _text(self, doc):
        path = self.dir / "doc.docx"
        doc.save(path)
        return extract_text(path)

    def test_body_and_table_in_document_order(self):
        doc = Document()
        doc.add_paragraph("before")
        doc.add_table(rows=1, cols=2)
        doc.tables[0].cell(0, 0).text = "left"
        doc.tables[0].cell(0, 1).text = "right"
        doc.add_paragraph("after")
        self.assertEqual(self._text(doc).split(), ["before", "left", "right", "after"])

    def test_merged_cells_are_read_once(self):
        doc = Document()
        table = doc.add_table(rows=3, cols=3)
        table.cell(0, 0).merge(table.cell(0, 2)).text = "horizontal"
        table.cell(1, 0).merge(table.cell(2, 0)).text = "vertical"
        table.cell(1, 1).merge(table.cell(2, 2)).text = "block"
        self.assertEqual(self._text(doc).split(), ["horizontal", "vertical", "block"])

    def test_nested_table_is_read_once(self):
        doc = Document()
        cell = doc.add_table(rows=1, cols=1).cell(0, 0)
        cell.text = "outer"
        cell.add_table(rows=1, cols=1).cell(0, 0).text = "inner"
        self.assertEqual(self._text(doc).split(), ["outer", "inner"])

    def test_same_text_in_two_cells_is_reported_twice(self):
        doc = Document()
        table = doc.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "utilise it"
        table.cell(0, 1).text = "utilise it"
        matches = find_matches(self._text(doc), [GlossaryEntry("utilise", "use", "")])
        self.assertEqual([m.context for m in matches], ["utilise it", "utilise it"])

    def test_term_is_not_matched_across_two_cells(self):
        doc = Document()
        table = doc.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "the"
        table.cell(0, 1).text = "the"
        self.assertEqual(find_matches(self._text(doc), [GlossaryEntry("the the", "", "")]), [])

    def test_table_inside_content_control(self):
        doc = Document()
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "controlled"
        table = doc.tables[0]._tbl
        sdt = parse_xml(f"<w:sdt {nsdecls('w')}><w:sdtContent/></w:sdt>")
        table.addprevious(sdt)
        sdt[0].append(table)
        self.assertEqual(self._text(doc).split(), ["controlled"])

    def test_automatic_table_of_contents_is_not_read(self):
        """Its entries repeat the headings, which are read already."""
        doc = Document()
        doc.add_paragraph("Heading")
        doc.paragraphs[0]._p.addprevious(parse_xml(
            f"<w:sdt {nsdecls('w')}><w:sdtPr><w:docPartObj>"
            '<w:docPartGallery w:val="Table of Contents"/></w:docPartObj></w:sdtPr>'
            "<w:sdtContent><w:p><w:r><w:t>Heading</w:t></w:r></w:p></w:sdtContent></w:sdt>"
        ))
        self.assertEqual(self._text(doc).split(), ["Heading"])

    def test_table_next_to_contents_in_one_control_is_read(self):
        doc = Document()
        doc.add_table(rows=1, cols=1).cell(0, 0).text = "kept"
        table = doc.tables[0]._tbl
        outer = parse_xml(
            f"<w:sdt {nsdecls('w')}><w:sdtContent><w:sdt><w:sdtPr><w:docPartObj>"
            '<w:docPartGallery w:val="Table of Contents"/></w:docPartObj></w:sdtPr>'
            "<w:sdtContent/></w:sdt></w:sdtContent></w:sdt>"
        )
        table.addprevious(outer)
        outer[0].append(table)
        self.assertEqual(self._text(doc).split(), ["kept"])

    def test_doc_file_is_rejected_with_advice(self):
        path = self.dir / "old.doc"
        path.write_bytes(b"\xd0\xcf\x11\xe0")
        with self.assertRaisesRegex(ValueError, r"\.docx"):
            extract_text(path)


class MatchingTests(unittest.TestCase):
    def _count(self, term, text):
        return len(find_matches(text, [GlossaryEntry(term, "x", "")]))

    def test_terms_with_symbols_at_the_edge(self):
        for term, text in (
            ("C++", "Written in C++ and C."),
            ("C#", "Use C#, not Java."),
            (".NET", "Install .NET first."),
            ("e.g.", "a system (e.g., Windows)"),
            ("i.e.", "support, i.e., the help desk"),
            ("(s)", "the file(s) here"),
        ):
            with self.subTest(term=term):
                self.assertEqual(self._count(term, text), 1)

    def test_word_edges_still_need_a_boundary(self):
        self.assertEqual(self._count("use", "reuse used USE"), 1)
        self.assertEqual(self._count("C++", "ABC++ is a name"), 0)

    def test_symbol_terms_found_before_are_still_found(self):
        self.assertEqual(self._count("C++", "the C++11 standard"), 1)
        self.assertEqual(self._count(".NET", "an ASP.NET page"), 1)


def _matches(count):
    text = " ".join(f"Item {i} is prior to it." for i in range(count))
    return find_matches(text, [GlossaryEntry("prior to", "before", "")])


def _answers(verdicts):
    return [
        {"index": i, "confirmed": v, "reason": f"reason {i}"}
        for i, v in enumerate(verdicts, 1)
    ]


class AiTests(TempDirTest):
    """Claude is replaced by a stub that returns a fixed reply."""

    def _confirm(self, matches, reply, stop_reason="end_turn"):
        response = SimpleNamespace(
            content=[SimpleNamespace(type="text", text=reply)] if reply is not None else [],
            stop_reason=stop_reason,
            usage=SimpleNamespace(input_tokens=1, output_tokens=1),
        )
        with mock.patch.object(matcher.anthropic, "Anthropic") as client, \
                contextlib.redirect_stdout(io.StringIO()):
            client.return_value.beta.messages.create.return_value = response
            result = confirm_with_claude(matches)
        self.request = client.return_value.beta.messages.create.call_args.kwargs
        return result

    def _states(self, matches):
        return [
            "review" if getattr(m, "needs_review", False) else "violation" if m.ai_confirmed else "skipped"
            for m in matches
        ]

    def test_complete_reply(self):
        matches = self._confirm(_matches(2), json.dumps(_answers([True, False])))
        self.assertEqual(self._states(matches), ["violation", "skipped"])

    def test_reply_in_code_fence(self):
        reply = "```json\n" + json.dumps(_answers([False, True])) + "\n```"
        self.assertEqual(self._states(self._confirm(_matches(2), reply)), ["skipped", "violation"])

    def test_truncated_reply_keeps_the_finished_answers(self):
        full = json.dumps(_answers([False, True, True, True]))
        cut = full[:full.index("reason 3")]
        matches = self._confirm(_matches(4), cut, stop_reason="max_tokens")
        self.assertEqual(self._states(matches), ["skipped", "violation", "review", "review"])
        self.assertIn("review", matches[2].ai_reason)

    def test_item_missing_from_the_reply_is_not_skipped(self):
        matches = self._confirm(_matches(3), json.dumps(_answers([True, False])))
        self.assertEqual(self._states(matches), ["violation", "skipped", "review"])

    def test_unusable_replies_need_review(self):
        for reply in (
            None, "", "Sorry, I cannot do that.", "{}", "[1, null]",
            '[{"index": 1}]',
            '[{"index": 1, "confirmed": false}]',
            '[{"index": 1, "confirmed": false, "reason": " "}]',
            # contradictory decisions
            '[{"index": 1, "confirmed": true}, {"index": 1, "confirmed": false, "reason": "r"}]',
            json.dumps([{"index": 1, "confirmed": v, "reason": "r"} for v in (True, False)]),
            # an example outside the answer array is not a decision
            'Example: {"index": 1, "confirmed": false, "reason": "OK"}\n[]',
            '[]\n{"index": 1, "confirmed": false, "reason": "OK"}',
            '[{"index": 1, "confirmed": "false"}]',
            '[{"index": "x", "confirmed": false}]',
            '[{"index": 0, "confirmed": false}]',
            '[{"index": true, "confirmed": false}]',
        ):
            with self.subTest(reply=reply):
                self.assertEqual(self._states(self._confirm(_matches(1), reply)), ["review"])

    def test_second_check_clears_the_review_flag(self):
        matches = self._confirm(_matches(1), "[]")
        self._confirm(matches, json.dumps(_answers([True])))
        self.assertEqual(self._states(matches), ["violation"])

    def test_output_limit_leaves_room_for_many_items(self):
        self._confirm(_matches(100), "[]")
        self.assertGreaterEqual(self.request["max_tokens"], 100 * 80)

    def test_reports_count_review_items_separately(self):
        matches = self._confirm(_matches(3), json.dumps(_answers([True, False])))
        text = write_text(matches, self.dir / "r.txt").read_text(encoding="utf-8")
        self.assertIn("Violations: 1  (skipped by AI: 1, needs review: 1)", text)
        with open(write_csv(matches, self.dir / "r.csv"), encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 2)
        self.assertIn("review", rows[1]["AI Reason"])


class CommandLineTests(TempDirTest):
    def _run(self, document, glossary):
        out, err = io.StringIO(), io.StringIO()
        argv = ["main.py", str(document), str(glossary), "--no-ai", "--out", str(self.dir)]
        code = 0
        with mock.patch.object(sys, "argv", argv), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                main.main()
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def test_bundled_samples(self):
        """All three sample formats give the same 16 results."""
        expected = {
            "utilise": 1, "in order to": 1, "prior to": 2, "subsequent to": 1,
            "on a regular basis": 1, "due to the fact that": 1, "make sure": 2,
            "set up": 2, "start up": 1, "shut down": 1, "e.g.": 1, "i.e.": 1,
            "the the": 1,
        }
        for suffix in ("txt", "docx", "pdf"):
            with self.subTest(suffix=suffix):
                code, out, _ = self._run(
                    DATA / f"sample_document.{suffix}", DATA / "glossary_sample.csv")
                self.assertEqual(code, 0)
                self.assertIn("17 entries loaded", out)
                report = self.dir / "sample_document_violations.csv"
                with open(report, encoding="utf-8", newline="") as f:
                    found = [row["Wrong Term"] for row in csv.DictReader(f)]
                self.assertEqual({t: found.count(t) for t in found}, expected)

    def test_sample_pdf_text_is_on_the_page(self):
        """Text outside the page is still extracted, so the 16 results do not show it."""
        with pdfplumber.open(DATA / "sample_document.pdf") as pdf:
            for page in pdf.pages:
                self.assertTrue(page.chars)
                outside = [c["text"] for c in page.chars
                           if c["x0"] < 0 or c["x1"] > page.width
                           or c["top"] < 0 or c["bottom"] > page.height]
                self.assertEqual(outside, [])

    def test_unusable_glossary_stops_the_run(self):
        glossary = self.dir / "empty.csv"
        glossary.write_text("term,replacement\nutilise,use\n", encoding="utf-8")
        code, _, err = self._run(DATA / "sample_document.txt", glossary)
        self.assertEqual(code, 1)
        self.assertIn("wrong_term", err)
        self.assertFalse((self.dir / "sample_document_violations.csv").exists())


if __name__ == "__main__":
    unittest.main()
