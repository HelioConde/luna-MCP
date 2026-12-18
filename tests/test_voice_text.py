"""Synthetic transcript fixtures; no microphone, voice identity or commands."""
import unittest

from integracoes.luna_voice_text import (
    InputKind, MAX_TRANSCRIPT_CHARS, VoiceInput, VoicePhase, interpret_transcript,
)


class VoiceTextTests(unittest.TestCase):
    def test_disabled_ignores_even_explicit_call(self):
        for text in ("Luna", "Luna, como está a conexão?", "Luna, pare."):
            with self.subTest(text=text):
                self.assertEqual(interpret_transcript(text, VoicePhase.DISABLED),
                                 VoiceInput(InputKind.IGNORE))

    def test_exact_wake_word(self):
        for text in ("Luna", "luna.", "LUNA!", " Luna? ", "Luna..."):
            with self.subTest(text=text):
                self.assertEqual(interpret_transcript(text, VoicePhase.WAITING),
                                 VoiceInput(InputKind.WAKE))

    def test_call_with_request(self):
        for text in ("Luna, como está a conexão?", "Luna como está a conexão?",
                     "LUNA: como está a conexão?"):
            with self.subTest(text=text):
                self.assertEqual(interpret_transcript(text, VoicePhase.WAITING),
                                 VoiceInput(InputKind.REQUEST, "como está a conexão?"))

    def test_no_false_wake_for_embedded_or_joined_words(self):
        for text in ("A Luna está pronta", "Lunar", "Luna123", "Luna.com",
                     "Luna,como", "Luna_ajuda", "Lunático", "Lunа", "Oi, Luna"):
            with self.subTest(text=text):
                self.assertEqual(interpret_transcript(text, VoicePhase.WAITING),
                                 VoiceInput(InputKind.IGNORE))

    def test_followup_only_in_listening_phase(self):
        text = "Como está o andamento?"
        self.assertEqual(interpret_transcript(text, VoicePhase.LISTENING),
                         VoiceInput(InputKind.REQUEST, text))
        for phase in (VoicePhase.WAITING, VoicePhase.PROCESSING, VoicePhase.RESPONDING):
            self.assertEqual(interpret_transcript(text, phase), VoiceInput(InputKind.IGNORE))

    def test_cancellation_is_conversation_only(self):
        for phase in (VoicePhase.LISTENING, VoicePhase.PROCESSING, VoicePhase.RESPONDING):
            for text in ("Luna, pare.", "Luna, CANCELE!", "Luna, pare de falar"):
                self.assertEqual(interpret_transcript(text, phase), VoiceInput(InputKind.CANCEL))
        self.assertEqual(interpret_transcript("pare", VoicePhase.LISTENING),
                         VoiceInput(InputKind.CANCEL))
        for phase in (VoicePhase.WAITING, VoicePhase.RESPONDING):
            self.assertEqual(interpret_transcript("pare", phase), VoiceInput(InputKind.IGNORE))
        self.assertEqual(interpret_transcript("Luna, pare.", VoicePhase.WAITING),
                         VoiceInput(InputKind.IGNORE))
        self.assertEqual(interpret_transcript("Luna, pare de listar arquivos", VoicePhase.LISTENING),
                         VoiceInput(InputKind.REQUEST, "pare de listar arquivos"))

    def test_busy_ignores_new_request(self):
        for phase in (VoicePhase.PROCESSING, VoicePhase.RESPONDING):
            self.assertEqual(interpret_transcript("Luna, estado?", phase),
                             VoiceInput(InputKind.IGNORE))
            self.assertEqual(interpret_transcript("Luna", phase), VoiceInput(InputKind.IGNORE))

    def test_uncertain_transcript_does_not_dispatch_or_cancel(self):
        for text in ("Luna, estado?", "Luna, pare."):
            for phase in VoicePhase:
                expected = InputKind.CLARIFY if phase is VoicePhase.LISTENING else InputKind.IGNORE
                self.assertEqual(interpret_transcript(text, phase, uncertain=True),
                                 VoiceInput(expected))

    def test_wake_only_during_listening_requests_clarification(self):
        self.assertEqual(interpret_transcript("Luna.", VoicePhase.LISTENING),
                         VoiceInput(InputKind.CLARIFY))

    def test_invalid_inputs_and_silence_are_ignored(self):
        for text in (None, 42, "", "   ", "Luna\x00", "Luna\npare",
                     "Luna\u200b", "Luna " + "x" * MAX_TRANSCRIPT_CHARS):
            self.assertEqual(interpret_transcript(text, VoicePhase.LISTENING),
                             VoiceInput(InputKind.IGNORE))
        self.assertEqual(interpret_transcript("Luna", "waiting"), VoiceInput(InputKind.IGNORE))
        self.assertEqual(interpret_transcript("Luna", VoicePhase.WAITING, uncertain=1),
                         VoiceInput(InputKind.IGNORE))


if __name__ == "__main__":
    unittest.main()
