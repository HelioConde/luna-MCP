"""Prepare plain Portuguese speech text; no audio engine or I/O.

This is a pure, transient text plan. It does not speak, transmit, store or
authorize anything. A future adapter must check local consent and cancellation
before each fragment, and use plain-text mode, never SSML or command arguments.
"""
from dataclasses import dataclass, field
import unicodedata


LOCALE = "pt-BR"
MAX_RESPONSE_CHARS = 4096
MAX_FRAGMENT_CHARS = 240
_SENTENCE_ENDINGS = (".", "!", "?", "…")
_ALLOWED_CONTROLS = "\t\n\r"


class SpeechPlanError(ValueError):
    """Unusable text plan; messages intentionally omit the input."""


@dataclass(frozen=True)
class SpeechPlan:
    fragments: tuple[str, ...] = field(repr=False)
    locale: str = field(default=LOCALE, init=False)


def prepare_speech(text):
    """Return bounded plain-text fragments or reject without truncation.

    Whitespace is normalized to single spaces. All other characters are kept
    verbatim. Prefer a sentence boundary when a fragment would exceed its
    limit, otherwise split at a word boundary. Invalid/overlong input has no
    plan; the caller can use its existing visual response instead.
    """
    if type(text) is not str:
        raise SpeechPlanError("expected plain text")
    if not 0 < len(text) <= MAX_RESPONSE_CHARS:
        raise SpeechPlanError("response length outside limit")
    if "<" in text or ">" in text:
        raise SpeechPlanError("markup or angle brackets not supported")
    if any(unicodedata.category(ch).startswith("C") and ch not in _ALLOWED_CONTROLS
           for ch in text):
        raise SpeechPlanError("unsupported control character")
    words = text.split()
    if not words:
        raise SpeechPlanError("empty response")
    if any(len(word) > MAX_FRAGMENT_CHARS for word in words):
        raise SpeechPlanError("word exceeds fragment limit")

    fragments = []
    start = 0
    while start < len(words):
        end = start
        used = 0
        preferred = None
        while end < len(words):
            length = len(words[end]) + (1 if end > start else 0)
            if used + length > MAX_FRAGMENT_CHARS:
                break
            used += length
            end += 1
            if words[end - 1].endswith(_SENTENCE_ENDINGS):
                preferred = end
        # If there is more text, prefer a complete phrase if available.
        # Every individual word fits, so end always advances.
        cut = preferred if end < len(words) and preferred is not None else end
        fragments.append(" ".join(words[start:cut]))
        start = cut
    return SpeechPlan(tuple(fragments))
