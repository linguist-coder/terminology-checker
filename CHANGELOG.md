# Changelog

## Unreleased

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
