"""Term matching: rule-based detection + Claude API contextual judgment."""

import json
import os
import re
from dataclasses import dataclass

import anthropic

from .extractor import GlossaryEntry

# Upper limit for the reply, not a cost: only tokens actually written are billed.
MAX_OUTPUT_TOKENS = 16000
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
    sentences = _split_sentences(text)

    for entry in glossary:
        if not entry.wrong_term:
            continue
        pattern = _term_pattern(entry.wrong_term)
        for sentence in sentences:
            for m in pattern.finditer(sentence):
                matches.append(Match(
                    wrong_term=entry.wrong_term,
                    correct_term=entry.correct_term,
                    context=sentence.strip(),
                    position=m.start(),
                    notes=entry.notes,
                ))

    return matches


def _term_pattern(term: str) -> re.Pattern:
    """Match whole words. An edge that is a symbol, as in "C++" or "e.g.", needs no boundary."""
    start = r"\b" if re.match(r"\w", term) else ""
    end = r"\b" if re.search(r"\w\Z", term) else ""
    return re.compile(start + re.escape(term) + end, re.IGNORECASE)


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
