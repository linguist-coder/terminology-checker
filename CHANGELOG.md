# Changelog

## 2026-12-27

### Fixed

- About half of the text in `data/sample_document.pdf` was printed outside the page and could not be seen. The file and the script that makes it are corrected. The text is the same and still gives 16 results.

## 2026-12-26

### Fixed

- Terms split by a line wrap were missed, for example `prior` at the end of a line and `to` at the start of the next, or `utili-` / `se`. The checker now finds most of them in PDF, Word and text files. In PDF files it uses positions, font sizes and ruled lines to keep list items, headings, paragraphs, table cells and columns apart. See "Known limits" in the README for the cases it still misses.
- In a PDF with columns or a table, words side by side in different columns or cells could give a false result. They are now kept apart in most cases, when the gap between them is clearly wider than a space.
- The second half of a divided word is no longer reported as a term when the word is divided with a soft hyphen character (U+00AD). The same applies after the prefixes de, dis, inter, mis, over, pre, re, sub and un, unless the next word is a common joining word such as `and` or `with`. For example, `view` is not reported in `pre-` / `view`. See "Known limits" in the README.

### Changed

- The context shown for each result is now always one line. Where a hyphen ended a line, it stays visible, as in `utili-se`.

The sample documents still give 16 results.

## 2026-12-25

### Fixed

- A glossary saved as "CSV UTF-8" in Excel could load 0 terms without a warning, so the report showed no violations. These files now load correctly.
- The checker now stops with an error if the glossary has no `wrong_term` column or no terms.
- Text in Word tables was not checked. The checker now reads tables, including nested tables and tables inside content controls.
- Terms that start or end with a symbol, such as `C++`, `.NET` and `e.g.`, were missed in most positions. In the sample documents this adds two results (`e.g.` and `i.e.`), so the rule-based count is now 16 instead of 14.
- If Claude's reply was cut off, every candidate was counted as a violation. If the reply left out a candidate, that candidate was dropped from the report. The checker now uses the finished answers. Candidates without a usable answer stay in the report as "needs review" and are counted separately. The reply limit went up from 1,024 to 16,000 tokens.
- A glossary row that left out the last column (`notes`) caused an error.

### Changed

- On the command line, a `.doc` file now gives a message asking you to save it as `.docx`. The old format could not be read before either.
- The context shown for each result now stops at blank lines, and at paragraph and cell edges in Word files.

### Added

- Automated tests. They need no API key. Run them with `python -m unittest discover`.
