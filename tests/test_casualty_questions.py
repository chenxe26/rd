"""Regression tests for unsupported injury/death counts in Phase 2-based chat."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chat_server import classify_intent, answer_from_evidence, phase2_incidents_from_posts


SAMPLE_POSTS = [{
    "id": 1, "status": "regular", "time": "2027-01-12 09:00",
    "text": "12 families at Pine School need drinking water and food.",
    "places": ["Pine School"], "needs": ["drinking water", "food"],
    "amounts": ["12 families"], "urgency": "high", "need_type": "water",
    "kind": "request", "duplicate_of": None,
}]


def fake_chat_people(**kwargs):
    return {"message": {"content": '{"intent":"people"}'}}


class TestCasualtyGuard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.incidents = phase2_incidents_from_posts(SAMPLE_POSTS)

    def test_injury_count_not_mistaken_for_affected_families(self):
        # Simulate actual Ollama misclassifying an injury question as 'people'.
        intent = classify_intent("How many people were injured at Pine School?", fake_chat_people)
        self.assertEqual(intent, "casualties")
        result = answer_from_evidence("p2-1", intent, incidents=self.incidents)
        self.assertIn("does not establish", result["answer"])
        self.assertNotIn("12 families", result["answer"])

    def test_deaths_are_not_inferred_from_affected_count(self):
        self.assertEqual(classify_intent("How many died?", fake_chat_people), "casualties")
        self.assertEqual(classify_intent("Any casualties?", fake_chat_people), "casualties")

    def test_ordinary_affected_people_question_still_works(self):
        intent = classify_intent("How many families are affected?", fake_chat_people)
        self.assertEqual(intent, "people")
        result = answer_from_evidence("p2-1", intent, incidents=self.incidents)
        self.assertIn("12 families", result["answer"])

    def test_needs_unchanged(self):
        def fake_chat_needs(**kwargs):
            return {"message": {"content": '{"intent":"needs"}'}}
        intent = classify_intent("What supplies are needed?", fake_chat_needs)
        self.assertEqual(intent, "needs")
        result = answer_from_evidence("p2-1", intent, incidents=self.incidents)
        self.assertIn("drinking water", result["answer"])

    def test_model_still_called_for_casualty_question(self):
        seen = []
        def counting_chat(**kwargs):
            seen.append(kwargs)
            return fake_chat_people()
        self.assertEqual(classify_intent("Were people injured?", counting_chat), "casualties")
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["model"], "llama3.2")


if __name__ == "__main__":
    unittest.main()
