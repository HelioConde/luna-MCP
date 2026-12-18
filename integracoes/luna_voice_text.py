"""Pure interpretation of synthetic pt-BR transcripts; no audio or actions.

The caller supplies an existing voice phase. This module does not enable voice,
identify a speaker, authorize a request, dispatch a task or retain transcripts.
A future adapter must enforce consent, permissions, and real session state.
"""
import re
import unicodedata
from dataclasses import dataclass
from enum import Enum


class VoicePhase(str, Enum):
    DISABLED = "disabled"
    WAITING = "waiting"
    LISTENING = "listening"
    PROCESSING = "processing"
    RESPONDING = "responding"


class InputKind(str, Enum):
    IGNORE = "ignore"
    WAKE = "wake"
    REQUEST = "request"
    CANCEL = "cancel"
    CLARIFY = "clarify"


@dataclass(frozen=True)
class VoiceInput:
    kind: InputKind
    text: str | None = None


MAX_TRANSCRIPT_CHARS = 4096
# Require an exact word and a separator followed by whitespace or end of
# input. "Lunar", "Luna.com", embedded mentions and joined words do not wake.
_WAKE = re.compile(r"^luna(?=$| |[,.!?:]+(?: |$))", re.ASCII | re.IGNORECASE)
_SEPARATORS = " ,.!?:"
_CANCEL = frozenset(("pare", "cancelar", "cancele", "pare de falar", "cancele a conversa"))


def interpret_transcript(text, phase, *, uncertain=False):
    """Classify text for a voice UI, without granting or executing anything.

    WAITING requires the wake word at the start; LISTENING permits one
    subsequent request. While busy, only an explicit prefixed cancellation
    is recognized. Silence/timeout and emergency stop are separate events.
    REQUEST is conversational input, never an authorization or a command.
    """
    if (type(phase) is not VoicePhase or phase is VoicePhase.DISABLED
            or type(uncertain) is not bool):
        return VoiceInput(InputKind.IGNORE)
    if (type(text) is not str or not 0 < len(text) <= MAX_TRANSCRIPT_CHARS
            or any(unicodedata.category(ch).startswith("C") for ch in text)):
        return VoiceInput(InputKind.IGNORE)
    text = text.strip()
    if not text:
        return VoiceInput(InputKind.IGNORE)
    if uncertain:
        kind = InputKind.CLARIFY if phase is VoicePhase.LISTENING else InputKind.IGNORE
        return VoiceInput(kind)

    match = _WAKE.match(text)
    addressed = match is not None
    if addressed:
        text = text[match.end():].lstrip(_SEPARATORS)
    if not addressed and phase is not VoicePhase.LISTENING:
        return VoiceInput(InputKind.IGNORE)

    cancel_text = text.rstrip(".!?").strip().casefold()
    if cancel_text in _CANCEL:
        kind = InputKind.IGNORE if phase is VoicePhase.WAITING else InputKind.CANCEL
        return VoiceInput(kind)
    if phase in (VoicePhase.PROCESSING, VoicePhase.RESPONDING):
        return VoiceInput(InputKind.IGNORE)
    if not text:
        return VoiceInput(InputKind.WAKE if phase is VoicePhase.WAITING else InputKind.CLARIFY)
    return VoiceInput(InputKind.REQUEST, text)
