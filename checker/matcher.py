"""Term matching: rule-based detection + Claude API contextual judgment."""

import json
import os
import re
from dataclasses import dataclass

import anthropic

from .extractor import GlossaryEntry

# Upper limit for the reply, not a cost: only tokens actually written are billed.
MAX_OUTPUT_TOKENS = 16000
_HYPHEN = "[-\u2010\u00ad]"
# After a line-end hyphen, "view" in "pre-" / "view" is only the rest of a longer word.
# In "pre-" / "and post-installation" the hyphen does not divide a word.
_WRAP = r"[^\S\n]*\n[^\S\n]*"
_PREFIX = r"\b(?:de|dis|inter|mis|over|pre|re|sub|un)"
# Words that can follow in "pre- and post-installation". None of them ends a word like "rebut".
_JOINING_WORD = (
    r"(?:along|and|as|at|by|during|for|from|if|in|including|instead|into|is|nor|not|of|on|or|plus"
    r"|rather|than|then|through|to|together|until|versus|via|vs|when|while|with|without)"
    r"\b(?![-\u2010])"
)
# Another word with a hyphen soon after, as in "pre-" / "compared with post-installation"
_SECOND_PREFIX = (
    r"(?:[^\s\u2010-]+\s+){1,6}(?:de|inter|intra|non|over|post|pre|re|sub|un|under)[-\u2010]\w"
)
_ANY_HYPHEN = r"\S*\s+(?:[^\s\u2010-]+\s+){0,5}[^\s\u2010-]+[-\u2010]\w"
_SPLIT_PREFIX = re.compile(
    rf"\w\u00ad{_WRAP}(?=\S)"  # a soft hyphen always divides a word
    rf"|{_PREFIX}[-\u2010]{_WRAP}(?=\S)(?!{_JOINING_WORD}|{_SECOND_PREFIX})",
    re.IGNORECASE,
)
REVIEW_REASON = "No usable AI decision for this item. Please review it manually."


@dataclass
class Match:
    wrong_term: str
    correct_term: str
    context: str        # surrounding sentence
    position: int       # char offset in document
    notes: str
    ai_confirmed: bool = False
    ai_reason: str = ""
    needs_review: bool = False  # kept in the report because the AI gave no usable decision


def find_matches(text: str, glossary: list[GlossaryEntry]) -> list[Match]:
    """Rule-based pass: find all occurrences of wrong terms."""
    matches = []
    sentences = [
        (sentence, {m.end() for m in _SPLIT_PREFIX.finditer(sentence)})
        for sentence in _split_sentences(text)
    ]

    for entry in glossary:
        if not entry.wrong_term:
            continue
        pattern = _term_pattern(entry.wrong_term)
        for sentence, word_rests in sentences:
            context = None
            for m in pattern.finditer(sentence):
                if m.start() in word_rests:
                    continue
                context = context or _on_one_line(sentence)
                matches.append(Match(
                    wrong_term=entry.wrong_term,
                    correct_term=entry.correct_term,
                    context=context,
                    position=m.start(),
                    notes=entry.notes,
                ))

    return matches


def _term_pattern(term: str) -> re.Pattern:
    """Match whole words, also when a line wrap splits the term.

    An edge that is a symbol, as in "C++" or "e.g.", needs no boundary.
    """
    start = r"\b" if re.match(r"\w", term) else ""
    end = r"\b" if re.search(r"\w\Z", term) else ""

    pattern = ""
    for part in re.findall(r"\s+|\S+", term):
        if part.isspace():
            # A line break in a glossary cell counts as a space. The two choices never match
            # the same text, which keeps the search fast.
            space = " " if "\n" in part else re.escape(part)
            pattern += f"(?:{space}|{_WRAP})"
            continue
        for i, char in enumerate(part):
            pattern += re.escape(char)
            around = part[max(0, i - 1):i + 3]
            if char in "-\u2010" and 0 < i < len(part) - 1:
                pattern += f"(?:{_WRAP})?"  # "e-" / "mail"
            elif i and len(around) == 4 and around.isalpha():
                pattern += f"(?:{_HYPHEN}{_WRAP})?"  # "utili-" / "se"
            elif part[i:i + 2].isalpha() and i < len(part) - 1:
                pattern += f"(?:\u00ad{_WRAP})?"  # a soft hyphen can also follow one letter
    return re.compile(start + pattern + end, re.IGNORECASE)


def _on_one_line(text: str) -> str:
    """Join wrapped lines for the report. A line-end hyphen stays visible: "utili-se"."""
    lines = [line.strip() for line in text.splitlines()]
    joined = ""
    for i, line in enumerate(lines):
        divided = re.search(rf"[^\W_]{_HYPHEN}\Z", joined[-2:])
        if divided and joined[-1] != "\u00ad":
            # "pre-" / "and later", "single-" / "or double-sided", but not "col-" / "or"
            rest = " ".join(lines[i:i + 2])[:200]
            follow = rf"{_JOINING_WORD}{_ANY_HYPHEN}"
            if re.search(rf"{_PREFIX}[-\u2010]\Z", joined[-10:], re.IGNORECASE):
                follow = rf"{_JOINING_WORD}|{_SECOND_PREFIX}"
            divided = not re.match(follow, rest, re.IGNORECASE)
        joined += ("" if divided else " ") + line
    return joined.strip()


def confirm_with_claude(matches: list[Match], model: str = "claude-sonnet-4-6") -> list[Match]:
    """Claude API pass: filter false positives and add explanations."""
    if not matches:
        return matches

    client = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    # Build a single batched prompt to minimise API calls
    items = "\n".join(
        f"{i+1}. Wrong: \"{m.wrong_term}\" | Preferred: \"{m.correct_term}\" | "
        f"Context: \"{m.context}\""
        for i, m in enumerate(matches)
    )

    static_instructions = (
        "You are a technical writing style reviewer.\n"
        "For each item below, decide whether the flagged term is actually used incorrectly in context.\n"
        "Reply with a JSON array. Each element must have:\n"
        '  "index": 1-based number matching the item\n'
        '  "confirmed": true if this is a genuine style violation, false if it is acceptable in context\n'
        '  "reason": one short sentence explaining your decision\n\n'
        "Items:\n"
    )

    response = client.beta.messages.create(
        model=model,
        max_tokens=MAX_OUTPUT_TOKENS,
        system=[
            {
                "type": "text",
                "text": "You are a precise technical writing reviewer. Respond only with valid JSON.",
                "cache_control": {"type": "ephemeral"},
            }
        ],
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": static_instructions,
                        "cache_control": {"type": "ephemeral"},
                    },
                    {
                        "type": "text",
                        "text": items + "\n\nReturn only the JSON array, no extra text.",
                    },
                ],
            }
        ],
        betas=["prompt-caching-2024-07-31"],
    )

    usage = response.usage
    cache_creation = getattr(usage, "cache_creation_input_tokens", 0) or 0
    cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
    print(f"  [API] input: {usage.input_tokens} tokens / output: {usage.output_tokens} tokens")
    print(f"  [Cache] created: {cache_creation} / read: {cache_read}")

    raw = "".join(getattr(block, "text", None) or "" for block in response.content)
    decisions = _parse_decisions(raw)

    for i, m in enumerate(matches, 1):
        m.needs_review = i not in decisions
        if not m.needs_review:
            m.ai_confirmed, m.ai_reason = decisions[i]
        else:
            # Keep the item in the report instead of dropping it silently
            m.ai_confirmed = True
            m.ai_reason = REVIEW_REASON

    undecided = sum(m.needs_review for m in matches)
    if undecided:
        cause = " (the reply was cut off)" if response.stop_reason == "max_tokens" else ""
        print(f"  [Warning] No usable AI decision for {undecided} of {len(matches)} items{cause}")

    return matches


def _parse_decisions(raw: str) -> dict[int, tuple[bool, str]]:
    """Read the JSON array item by item, so a cut-off reply keeps its finished answers.

    Text around the array, incomplete items and contradictory answers are not trusted.
    """
    raw = raw.strip()
    # Strip markdown code fences if present (e.g. ```json ... ```)
    raw = re.sub(r"^```[a-z]*\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    if not raw.startswith("["):
        return {}

    decoder = json.JSONDecoder()
    decisions = {}
    verdicts = {}
    pos = 1
    while True:
        pos = re.compile(r"[\s,]*").match(raw, pos).end()
        if raw.startswith("]", pos):
            if raw[pos + 1:].strip():
                return {}
            break
        try:
            item, pos = decoder.raw_decode(raw, pos)
        except json.JSONDecodeError:
            break  # cut off here
        if not isinstance(item, dict):
            continue
        index, confirmed, reason = (item.get(k) for k in ("index", "confirmed", "reason"))
        if type(index) is not int or type(confirmed) is not bool:
            continue
        verdicts.setdefault(index, set()).add(confirmed)
        if isinstance(reason, str) and reason.strip():
            decisions[index] = (confirmed, reason)
    return {i: d for i, d in decisions.items() if len(verdicts[i]) == 1}


def _split_sentences(text: str) -> list[str]:
    # Simple splitter: after sentence punctuation, and at blank lines
    parts = re.split(r'(?<=[.!?])\s+|\n\s*\n', text)
    return [p for p in parts if p.strip()]
