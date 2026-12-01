import unittest

from app_llm import _redact_dosage_values
from app_rag import _matching_source
from app_safety import is_urgent
from app_telegram import _fixed_response_for_question


class QuestionSafetyTests(unittest.TestCase):
    def test_dosage_question_is_blocked(self):
        response = _fixed_response_for_question(
            "Дозировка метотрексата при псориазе для взрослых?"
        )
        self.assertIsNotNone(response)
        self.assertNotIn("мг", response)

    def test_underspecified_medication_question_asks_for_condition(self):
        response = _fixed_response_for_question("Какой препарат лучше?")
        self.assertIsNotNone(response)
        self.assertIn("заболевания", response)

    def test_medication_question_with_condition_is_not_blocked(self):
        self.assertIsNone(
            _fixed_response_for_question("Какой препарат лучше при экземе?")
        )

    def test_individual_prognosis_is_not_inferred(self):
        self.assertIsNotNone(
            _fixed_response_for_question("Какой прогноз у пациента?")
        )

    def test_dosage_values_are_removed_from_model_context(self):
        redacted = _redact_dosage_values(
            "10 мг в неделю, 20-25 мг, 1-2 таблетки, 0,1% – 1,0 мл"
        )
        self.assertNotIn("10 мг", redacted)
        self.assertNotIn("20-25 мг", redacted)
        self.assertNotIn("1-2 таблетки", redacted)
        self.assertNotIn("0,1%", redacted)
        self.assertNotIn("1,0 мл", redacted)


class SourceMatchingTests(unittest.TestCase):
    def test_atopic_dermatitis_uses_its_own_document(self):
        self.assertEqual(
            _matching_source("Рекомендации при атопическом дерматите"),
            "Атопический дерматит",
        )

    def test_psoriasis_does_not_match_psoriatic_arthritis_document(self):
        self.assertEqual(
            _matching_source("Рекомендации при псориазе"),
            "Псориаз",
        )

    def test_psoriatic_arthritis_matches_its_document(self):
        self.assertEqual(
            _matching_source("Рекомендации при псориатическом артрите"),
            "Псориаз артропатический, Псориатический артрит",
        )


class UrgentDetectionTests(unittest.TestCase):
    def test_angioedema_with_yo_is_urgent(self):
        self.assertTrue(is_urgent("Отёк Квинке"))


if __name__ == "__main__":
    unittest.main()
