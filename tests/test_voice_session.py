"""Synthetic transitions only, exercising text input and stale events."""
import unittest

from integracoes.luna_voice_session import SessionEvent, VoiceSession, advance
from integracoes.luna_voice_text import InputKind, VoicePhase, interpret_transcript


def step(session, event):
    return advance(session, event, generation=session.generation)


def say(session, text, *, uncertain=False):
    result = interpret_transcript(text, session.phase, uncertain=uncertain)
    return step(session, result.kind)


class VoiceSessionTests(unittest.TestCase):
    def waiting(self):
        return step(VoiceSession(), SessionEvent.ENABLE)

    def listening(self):
        return say(self.waiting(), "Luna.")

    def processing(self):
        return say(self.waiting(), "Luna, como está a conexão?")

    def responding(self):
        return step(self.processing(), SessionEvent.RESPONSE_STARTED)

    def test_disabled_by_default_and_no_automatic_enable(self):
        session = VoiceSession()
        self.assertEqual(session.phase, VoicePhase.DISABLED)
        for event in (*InputKind, *SessionEvent):
            if event not in (SessionEvent.ENABLE, SessionEvent.DISABLE):
                self.assertIs(step(session, event), session)
        self.assertIs(say(session, "Luna, estado?"), session)
        self.assertIs(advance(session, SessionEvent.ENABLE), session)
        self.assertIs(advance(session, SessionEvent.ENABLE, generation=False), session)

    def test_two_turns_with_required_wake(self):
        waiting = self.waiting()
        self.assertEqual(waiting.phase, VoicePhase.WAITING)
        self.assertIs(say(waiting, "Como está a conexão?"), waiting)
        listening = say(waiting, "Luna.")
        self.assertEqual(listening.phase, VoicePhase.LISTENING)
        processing = say(listening, "Como está a conexão?")
        self.assertEqual(processing.phase, VoicePhase.PROCESSING)
        self.assertIs(say(processing, "Luna, outra pergunta?"), processing)
        responding = step(processing, SessionEvent.RESPONSE_STARTED)
        self.assertEqual(responding.phase, VoicePhase.RESPONDING)
        done = step(responding, SessionEvent.RESPONSE_FINISHED)
        self.assertEqual(done.phase, VoicePhase.WAITING)
        self.assertEqual(done.generation, 5)
        self.assertIs(say(done, "Outra pergunta?"), done)

    def test_direct_call_and_request(self):
        self.assertEqual(self.processing().phase, VoicePhase.PROCESSING)

    def test_silence_returns_to_waiting_only_from_listening(self):
        listening = self.listening()
        timed_out = step(listening, SessionEvent.SILENCE)
        self.assertEqual(timed_out.phase, VoicePhase.WAITING)
        self.assertIs(say(timed_out, "Como está?"), timed_out)
        for session in (self.waiting(), self.processing(), self.responding()):
            self.assertIs(step(session, SessionEvent.SILENCE), session)

    def test_uncertainty_does_not_reopen_or_extend_session(self):
        listening = self.listening()
        self.assertIs(say(listening, "Luna, estado?", uncertain=True), listening)
        self.assertIs(step(listening, InputKind.CLARIFY), listening)
        self.assertEqual(step(listening, SessionEvent.SILENCE).phase, VoicePhase.WAITING)

    def test_cancel_discards_late_responses_after_new_request(self):
        first = self.processing()
        cancelled = say(first, "Luna, pare.")
        self.assertEqual(cancelled.phase, VoicePhase.WAITING)
        second = say(cancelled, "Luna, outro pedido?")
        self.assertEqual(second.phase, VoicePhase.PROCESSING)
        self.assertGreater(second.generation, first.generation)
        self.assertIs(advance(second, SessionEvent.RESPONSE_STARTED,
                              generation=first.generation), second)
        self.assertEqual(step(second, SessionEvent.RESPONSE_STARTED).phase,
                         VoicePhase.RESPONDING)

    def test_cancel_while_listening_or_responding(self):
        for session in (self.listening(), self.responding()):
            self.assertEqual(say(session, "Luna, pare.").phase, VoicePhase.WAITING)
            self.assertEqual(step(session, SessionEvent.CANCEL).phase, VoicePhase.WAITING)

    def test_disable_wins_and_old_enable_cannot_restart(self):
        for session in (self.waiting(), self.listening(), self.processing(), self.responding()):
            disabled = advance(session, SessionEvent.DISABLE, generation=-1)
            self.assertEqual(disabled.phase, VoicePhase.DISABLED)
            self.assertIs(advance(disabled, SessionEvent.ENABLE,
                                  generation=session.generation), disabled)
            self.assertIs(advance(disabled, SessionEvent.RESPONSE_FINISHED,
                                  generation=session.generation), disabled)

    def test_disable_already_disabled_invalidates_pending_enable(self):
        initial = VoiceSession()
        disabled = advance(initial, SessionEvent.DISABLE)
        self.assertEqual(disabled.phase, VoicePhase.DISABLED)
        self.assertEqual(disabled.generation, initial.generation + 1)
        self.assertIs(advance(disabled, SessionEvent.ENABLE,
                              generation=initial.generation), disabled)
        disabled_again = advance(disabled, SessionEvent.DISABLE)
        self.assertEqual(disabled_again.generation, disabled.generation + 1)
        self.assertIs(advance(disabled_again, SessionEvent.ENABLE,
                              generation=disabled.generation), disabled_again)
        self.assertEqual(step(disabled_again, SessionEvent.ENABLE).phase,
                         VoicePhase.WAITING)

    def test_failure_returns_to_disabled(self):
        for session in (self.waiting(), self.listening(), self.processing(), self.responding()):
            failed = step(session, SessionEvent.FAILURE)
            self.assertEqual(failed.phase, VoicePhase.DISABLED)
            self.assertIs(step(failed, InputKind.WAKE), failed)
            self.assertIs(advance(failed, SessionEvent.ENABLE,
                                  generation=session.generation), failed)

    def test_out_of_order_or_invalid_events_ignored(self):
        waiting = self.waiting()
        for event in ("enable", "disable", "request", None, SessionEvent.RESPONSE_STARTED,
                      SessionEvent.RESPONSE_FINISHED, SessionEvent.ENABLE):
            self.assertIs(step(waiting, event), waiting)
        listening = self.listening()
        self.assertIs(step(listening, InputKind.WAKE), listening)
        responding = self.responding()
        self.assertIs(step(responding, SessionEvent.RESPONSE_STARTED), responding)
        self.assertIs(advance(responding, SessionEvent.RESPONSE_FINISHED,
                              generation=responding.generation - 1), responding)

    def test_invalid_state_rejected(self):
        for phase, generation in (("waiting", 0), (VoicePhase.WAITING, -1),
                                  (VoicePhase.WAITING, True)):
            with self.assertRaises(ValueError):
                VoiceSession(phase, generation)


if __name__ == "__main__":
    unittest.main()
