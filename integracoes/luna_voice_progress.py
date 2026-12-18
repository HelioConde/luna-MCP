"""Pure progress model for synthetic spoken-fragment acknowledgments.

No audio, task dispatch, clocks, storage, networking or authority. A future
adapter must independently enforce local consent and report actual playback
events. The model is valid only for one continuously held VoiceSession.
"""
from dataclasses import dataclass, replace

from .luna_voice_output import MAX_RESPONSE_CHARS
from .luna_voice_session import VoiceSession
from .luna_voice_text import VoicePhase


@dataclass(frozen=True)
class SpeechProgress:
    generation: int
    total: int
    completed: int = 0

    def __post_init__(self):
        if (type(self.generation) is not int or self.generation < 0
                or type(self.total) is not int or not 1 <= self.total <= MAX_RESPONSE_CHARS
                or type(self.completed) is not int or not 0 <= self.completed <= self.total):
            raise ValueError("invalid speech progress")


def observe_response(session, *, generation, total):
    """Create counters after an explicit response-started event, not before.

    The caller must create at most one counter per response generation and
    supply the number of prepared fragments. No text is retained.
    """
    if (type(session) is not VoiceSession or session.phase is not VoicePhase.RESPONDING
            or type(generation) is not int or generation != session.generation):
        return None
    return SpeechProgress(generation, total)


def visible_progress(progress, session):
    """Return (completed, total) only for the currently observed response."""
    if (type(progress) is not SpeechProgress or type(session) is not VoiceSession
            or session.phase is not VoicePhase.RESPONDING
            or session.generation != progress.generation):
        return None
    return progress.completed, progress.total


def acknowledge_fragment(progress, session, *, generation, index):
    """Record one completed fragment, ignoring stale or out-of-order events.

    The index is zero-based. An acknowledgment represents completion, not
    scheduling or permission to play another fragment. Completion of all
    fragments does not itself advance the session or authorize any action.
    """
    if (visible_progress(progress, session) is None
            or type(generation) is not int or generation != progress.generation
            or type(index) is not int or index != progress.completed
            or progress.completed >= progress.total):
        return progress
    return replace(progress, completed=progress.completed + 1)
