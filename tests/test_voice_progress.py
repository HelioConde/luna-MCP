"""Synthetic playback counters; no audio engine, capture or external services."""
import unittest

from integracoes.luna_voice_output import MAX_RESPONSE_CHARS, prepare_speech
from integracoes.luna_voice_progress import (
    SpeechProgress, acknowledge_fragment, observe_response, visible_progress,
)
from integracoes.luna_voice_session import SessionEvent, VoiceSession, advance
from integracoes.luna_voice_text import VoicePhase, interpret_transcript


def step(session, event):
    return advance(session, event, generation=session.generation)


def say(session, text):
    return step(session, interpret_transcript(text, session.phase).kind)


class VoiceProgressTests(unittest.TestCase):
    def processing(self):
        waiting = step(VoiceSession(), SessionEvent.ENABLE)
        return say(waiting, "Luna, qual é o estado?")

    def responding(self):
        return step(self.processing(), SessionEvent.RESPONSE_STARTED)

    def observe(self, session, total=3):
        return observe_response(session, generation=session.generation, total=total)

    def ack(self, progress, session, index, generation=None):
        return acknowledge_fragment(progress, session, index=index,
                                    generation=session.generation if generation is None else generation)

    def test_does_not_show_progress_before_response_started(self):
        for session in (VoiceSession(), self.processing()):
            self.assertIsNone(self.observe(session))
        session = self.responding()
        self.assertIsNone(observe_response(session, generation=session.generation - 1, total=3))
        self.assertIsNone(observe_response(session, generation=True, total=3))
        self.assertEqual(visible_progress(self.observe(session), session), (0, 3))

    def test_counts_prepared_fragments_without_storing_text(self):
        plan = prepare_speech(" ".join(["situação"] * 100))
        session = self.responding()
        progress = self.observe(session, len(plan.fragments))
        self.assertGreater(progress.total, 1)
        self.assertNotIn("situação", repr(progress))
        for index in range(len(plan.fragments)):
            updated = self.ack(progress, session, index)
            self.assertEqual(updated.completed, index + 1)
            self.assertEqual(progress.completed, index)
            progress = updated
        self.assertEqual(visible_progress(progress, session), (progress.total, progress.total))
        self.assertEqual(session.phase, VoicePhase.RESPONDING)
        self.assertIs(self.ack(progress, session, progress.total), progress)
        finished = step(session, SessionEvent.RESPONSE_FINISHED)
        self.assertIsNone(visible_progress(progress, finished))

    def test_duplicate_out_of_order_and_invalid_indexes_ignored(self):
        session = self.responding()
        progress = self.observe(session)
        for index in (1, -1, True, False, "0", None):
            self.assertIs(self.ack(progress, session, index), progress)
        progress = self.ack(progress, session, 0)
        self.assertIs(self.ack(progress, session, 0), progress)
        self.assertIs(self.ack(progress, session, 2), progress)
        self.assertEqual(self.ack(progress, session, 1).completed, 2)

    def test_cancel_hides_progress_and_rejects_old_acknowledgments(self):
        session = self.responding()
        progress = self.ack(self.observe(session), session, 0)
        cancelled = say(session, "Luna, pare.")
        self.assertIsNone(visible_progress(progress, cancelled))
        self.assertIs(self.ack(progress, cancelled, 1, session.generation), progress)
        next_reply = step(say(cancelled, "Luna, outro pedido?"), SessionEvent.RESPONSE_STARTED)
        new_progress = self.observe(next_reply)
        self.assertIsNone(visible_progress(progress, next_reply))
        self.assertIs(self.ack(new_progress, next_reply, 0, session.generation), new_progress)
        self.assertEqual(self.ack(new_progress, next_reply, 0).completed, 1)

    def test_disable_and_failure_invalidate_observation(self):
        session = self.responding()
        progress = self.observe(session)
        for event in (SessionEvent.DISABLE, SessionEvent.FAILURE):
            disabled = step(session, event)
            self.assertIsNone(visible_progress(progress, disabled))
            self.assertIsNone(self.observe(disabled))
            self.assertIs(self.ack(progress, disabled, 0, session.generation), progress)

    def test_invalid_counts_rejected(self):
        for args in ((-1, 3, 0), (True, 3, 0), (0, 0, 0), (0, True, 0),
                     (0, MAX_RESPONSE_CHARS + 1, 0), (0, 3, 4), (0, 3, False)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                SpeechProgress(*args)
        self.assertEqual(SpeechProgress(0, MAX_RESPONSE_CHARS).completed, 0)

    def test_generation_required_even_when_current_session_matches(self):
        session = self.responding()
        progress = self.observe(session)
        for generation in (session.generation - 1, session.generation + 1, True, "3"):
            self.assertIs(self.ack(progress, session, 0, generation), progress)


if __name__ == "__main__":
    unittest.main()
