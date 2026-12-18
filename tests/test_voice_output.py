"""Only synthetic Portuguese text; no microphone or audio reproduction."""
import unittest

from integracoes.luna_voice_output import (
    LOCALE, MAX_RESPONSE_CHARS, MAX_FRAGMENT_CHARS, SpeechPlanError, prepare_speech,
)


class VoiceOutputTests(unittest.TestCase):
    def test_short_response_and_fixed_language(self):
        plan = prepare_speech("  Olá, Hélio.\n  Como posso ajudar?\t")
        self.assertEqual(plan.locale, "pt-BR")
        self.assertEqual(plan.locale, LOCALE)
        self.assertEqual(plan.fragments, ("Olá, Hélio. Como posso ajudar?",))

    def test_long_response_preserves_every_word_and_bounds_fragments(self):
        text = " ".join(["situação"] * 120)
        plan = prepare_speech(text)
        self.assertGreater(len(plan.fragments), 1)
        self.assertEqual(" ".join(plan.fragments), text)
        for fragment in plan.fragments:
            self.assertTrue(0 < len(fragment) <= MAX_FRAGMENT_CHARS)
            self.assertEqual(fragment.strip(), fragment)

    def test_prefers_sentence_boundary_over_mid_phrase_split(self):
        first = "Primeira frase."
        text = first + " " + " ".join(["palavra"] * 35)
        plan = prepare_speech(text)
        self.assertEqual(plan.fragments[0], first)
        self.assertEqual(" ".join(plan.fragments), text)
        self.assertTrue(all(len(f) <= MAX_FRAGMENT_CHARS for f in plan.fragments))

    def test_preserves_punctuation_and_decomposed_accents(self):
        text = "Ação, cafe\u0301, v0.15.0, 12,50 reais. Tudo bem?"
        self.assertEqual(" ".join(prepare_speech(text).fragments), text)

    def test_exact_limits_without_truncation(self):
        word = "a" * MAX_FRAGMENT_CHARS
        self.assertEqual(prepare_speech(word).fragments, (word,))
        text = ("a " * (MAX_RESPONSE_CHARS // 2)).rstrip() + "b"
        self.assertEqual(len(text), MAX_RESPONSE_CHARS)
        self.assertEqual(" ".join(prepare_speech(text).fragments), text)

    def test_rejects_overlong_input_or_word(self):
        for text in ("a " * MAX_RESPONSE_CHARS, "a" * (MAX_FRAGMENT_CHARS + 1)):
            with self.subTest(length=len(text)), self.assertRaises(SpeechPlanError):
                prepare_speech(text)

    def test_rejects_markup_without_interpreting_or_stripping_it(self):
        for text in ("<speak>Olá</speak>", "3 < 4", "texto > exemplo"):
            with self.subTest(text=text), self.assertRaises(SpeechPlanError):
                prepare_speech(text)

    def test_rejects_empty_nontext_and_hidden_controls(self):
        for text in (None, 123, True, b"hello", "", " \t\n ", "Olá\x00",
                     "Olá\u200b", "Olá\r\x1b"):
            with self.subTest(text=text), self.assertRaises(SpeechPlanError):
                prepare_speech(text)

    def test_repr_and_errors_do_not_include_response_text(self):
        synthetic = "CONTEUDO_FICTICIO_DE_TESTE"
        self.assertNotIn(synthetic, repr(prepare_speech(synthetic)))
        with self.assertRaises(SpeechPlanError) as caught:
            prepare_speech("<" + synthetic + ">")
        self.assertNotIn(synthetic, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
