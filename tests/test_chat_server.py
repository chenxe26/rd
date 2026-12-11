import sys
import json
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chat_server import answer_from_evidence, classify_intent

# This file tests the *synthetic demo* fixtures, independently of the active
# Phase 2 data/posts.json. Other tests exercise the live processed catalog.
DEMO_INCIDENTS = json.loads(
    (Path(__file__).resolve().parents[1] / "data" / "demo_incidents.json").read_text(encoding="utf-8")
)

class TestChat(unittest.TestCase):
    def test_chat_called_for_real_question(self):
        seen = []
        def fake_chat(**kwargs):
            seen.append(kwargs)
            return {'message': {'content': '{"intent":"needs"}'}}
        intent = classify_intent('Do families need water?', chat_func=fake_chat)
        self.assertEqual(intent, 'needs')
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]['model'], 'llama3.2')
        self.assertEqual(seen[0]['messages'][-1]['content'], 'Do families need water?')

    def test_bad_intent_cannot_add_claims(self):
        intent = classify_intent('What about hospitals?',
                chat_func=lambda **kwargs: {'message': {'content': '{"intent":"invented_hospital"}'}})
        self.assertEqual(intent, 'unknown')
        answer = answer_from_evidence('rd-101', intent, incidents=DEMO_INCIDENTS)
        self.assertNotIn('hospital', answer['answer'].lower())

    def test_needs_only_are_from_record(self):
        result = answer_from_evidence('rd-101', 'needs', incidents=DEMO_INCIDENTS)
        self.assertIn('200 families', result['answer'])
        self.assertNotIn('medical', result['answer'].lower())

    def test_missing_damage_not_declared_safe(self):
        result = answer_from_evidence('rd-101', 'damage', incidents=DEMO_INCIDENTS)
        self.assertIn('does not mean no damage', result['answer'])

    def test_safe_question_is_not_an_unsupported_claim(self):
        result = answer_from_evidence('rd-101', 'safety', incidents=DEMO_INCIDENTS)
        self.assertIn('cannot establish', result['answer'])

    def test_distance_is_always_approximate(self):
        result = answer_from_evidence('rd-101', 'distance', incidents=DEMO_INCIDENTS)
        self.assertIn('straight-line', result['answer'])
        self.assertIn('simulated', result['answer'])
        self.assertIn('not the incident-site', result['answer'])

    def test_unknown_distance(self):
        result = answer_from_evidence('rd-102', 'distance', incidents=DEMO_INCIDENTS)
        self.assertIn('No distance', result['answer'])

if __name__ == '__main__':
    unittest.main()
