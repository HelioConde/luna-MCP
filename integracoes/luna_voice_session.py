"""Pure voice conversation phase model for synthetic events.

No audio, clocks, network, task execution, storage or permission changes.
A phase is an observation/model, never a grant of microphone or PC access.
The future adapter must enforce local consent independently and report real
events; it must not treat this module as an authorization mechanism.
"""
from dataclasses import dataclass
from enum import Enum

from .luna_voice_text import InputKind, VoicePhase


class SessionEvent(Enum):
    ENABLE = "enable"
    DISABLE = "disable"
    SILENCE = "silence"
    CANCEL = "cancel"
    RESPONSE_STARTED = "response_started"
    RESPONSE_FINISHED = "response_finished"
    FAILURE = "failure"


@dataclass(frozen=True)
class VoiceSession:
    phase: VoicePhase = VoicePhase.DISABLED
    generation: int = 0

    def __post_init__(self):
        if type(self.phase) is not VoicePhase:
            raise ValueError("invalid voice phase")
        if type(self.generation) is not int or self.generation < 0:
            raise ValueError("invalid generation")


def advance(session, event, *, generation=None):
    """Return the next simulated state; do not perform the indicated action.

    ENABLE represents an explicit, already-consented local event, not a
    permission check or automatic start. Generations change at every phase
    transition. An adapter must bind asynchronous results to the generation
    of their source phase and use the new generation after a transition.
    DISABLE is deliberately unconditional and invalidates old events even
    if already disabled; revocation wins over stale work.

    SILENCE is a synthetic event from a listening timeout, not a timer.
    RESPONSE_STARTED means output actually began, not merely text received.
    InputKind values must come from the text interpreter for the same phase.
    """
    if type(session) is not VoiceSession:
        raise TypeError("expected VoiceSession")
    if type(event) not in (SessionEvent, InputKind):
        return session

    def move(phase):
        if phase is session.phase:
            return session
        return VoiceSession(phase, session.generation + 1)

    if event is SessionEvent.DISABLE:
        return VoiceSession(VoicePhase.DISABLED, session.generation + 1)
    if type(generation) is not int or generation != session.generation:
        return session

    phase = session.phase
    if phase is VoicePhase.DISABLED:
        if event is SessionEvent.ENABLE:
            return move(VoicePhase.WAITING)
        return session

    if event is SessionEvent.FAILURE:
        return move(VoicePhase.DISABLED)
    if event in (SessionEvent.CANCEL, InputKind.CANCEL):
        return move(VoicePhase.WAITING)
    if phase is VoicePhase.WAITING:
        if event is InputKind.WAKE:
            return move(VoicePhase.LISTENING)
        if event is InputKind.REQUEST:
            return move(VoicePhase.PROCESSING)
    elif phase is VoicePhase.LISTENING:
        if event is SessionEvent.SILENCE:
            return move(VoicePhase.WAITING)
        if event is InputKind.REQUEST:
            return move(VoicePhase.PROCESSING)
    elif phase is VoicePhase.PROCESSING:
        if event is SessionEvent.RESPONSE_STARTED:
            return move(VoicePhase.RESPONDING)
    elif phase is VoicePhase.RESPONDING:
        if event is SessionEvent.RESPONSE_FINISHED:
            return move(VoicePhase.WAITING)

    # Ignore duplicate, ambiguous and out-of-order events. CLARIFY deliberately
    # does not refresh the listening deadline or restart the session.
    return session
