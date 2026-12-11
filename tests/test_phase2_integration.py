"""Tests for turning Phase 2 processed posts into safe public incident data."""
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chat_server as server


POSTS = [
    {"id": 1, "status": "regular", "time": "2027-01-12 08:01", "sender": "+1-202-555-0155",
     "source_text": "Call reporter Nora Patel at +1-202-555-0155",
     "text": "At Walmart, 40 people need clean water. Call [PHONE].",
     "places": ["Walmart"], "needs": ["clean water"], "amounts": ["40 people"],
     "need_type": "water", "urgency": "high", "kind": "request", "duplicate_of": None,
     "location": {"latitude": 47.6097, "longitude": -122.3331, "accuracy_m": 800}},
    {"id": 2, "status": "regular", "time": "2027-01-12 08:05", "sender": "private-name",
     "text": "Walmart has 40 people without clean water.", "places": ["Walmart"],
     "needs": ["clean water"], "amounts": ["40 people"],
     "need_type": "water", "urgency": "medium", "kind": "request", "duplicate_of": 1,
     "location": None},
    {"id": 3, "status": "regular", "time": "2027-01-12 09:01", "sender": "another-person",
     "text": "The bridge at Walmart collapsed.", "places": ["Walmart"],
     "needs": [], "need_type": "other", "urgency": "low", "kind": "report",
     "duplicate_of": None, "location": None},
    {"id": 4, "status": "unbelievable", "sender": "PRIVATE-CALLER", "text": "Moon-sized wave",
     "places": ["Walmart"], "duplicate_of": None},
    {"id": 5, "status": "review", "sender": "PRIVATE-CALLER-2", "text": "uncertain",
     "places": ["Walmart"], "duplicate_of": None},
]


class TestPhase2Integration(unittest.TestCase):
    def test_dedup_and_distinct_same_area(self):
        catalog = server.phase2_incidents_from_posts(POSTS)
        self.assertEqual(set(catalog), {"p2-1", "p2-3"})
        self.assertEqual(catalog["p2-1"]["report_count"], 2)
        self.assertEqual(catalog["p2-1"]["example_source_ids"], ["#1", "#2"])
        self.assertEqual(catalog["p2-3"]["report_count"], 1)
        self.assertIn("bridge", catalog["p2-3"]["damage"][0])
        self.assertNotIn("Moon", json.dumps(catalog))

    def test_only_extract_exactly_supported_fields(self):
        changed = [dict(POSTS[0], needs=["oxygen cylinders"], amounts=["999 people"],
                        places=["Imaginary Island"])]
        catalog = server.phase2_incidents_from_posts(changed)
        self.assertEqual(catalog["p2-1"]["needs"], [])
        self.assertEqual(catalog["p2-1"]["amounts"], [])
        self.assertEqual(catalog["p2-1"]["name"], "Place not given")

    def test_private_fields_not_public(self):
        catalog = server.phase2_incidents_from_posts(POSTS)
        wire = json.dumps(server.public_incidents(catalog, "phase2_processed"))
        for secret in ["202-555-0155", "Nora Patel", "PRIVATE-CALLER", "source_text", "sender", "latitude", "47.6097"]:
            self.assertNotIn(secret, wire)
        self.assertIn("40 people", wire)
        self.assertIn("clean water", wire)

    def test_answers_cannot_reveal_reporter_coords_or_claim_distance(self):
        catalog = server.phase2_incidents_from_posts(POSTS)
        answer = server.answer_from_evidence("p2-1", "distance", incidents=catalog)
        self.assertIn("No distance", answer["answer"])
        self.assertNotIn("47.6097", answer["answer"])
        self.assertFalse(answer["demo"])

    def test_unsupported_number_is_not_invented(self):
        catalog = server.phase2_incidents_from_posts([dict(POSTS[2], amounts=[])])
        answer = server.answer_from_evidence("p2-3", "people", incidents=catalog)
        self.assertIn("not contain enough information", answer["answer"])

    def test_status_falls_back_to_snapshot_with_no_regular_posts(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "posts.json"
            path.write_text(json.dumps([POSTS[3]]))
            with patch.object(server, "POSTS_FILE", path):
                _, mode = server.load_incident_catalog()
                self.assertEqual(mode, "phase2_snapshot")
                path.write_text(json.dumps(POSTS))
                data, mode = server.load_incident_catalog()
                self.assertEqual(mode, "phase2_processed")
                self.assertEqual(len(data), 2)

    def test_bad_file_does_not_silently_look_live(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "posts.json"
            path.write_text("not JSON")
            with patch.object(server, "POSTS_FILE", path):
                with self.assertRaises(ValueError):
                    server.load_incident_catalog()

    def test_personal_contact_not_used_as_need(self):
        altered = [dict(POSTS[0], needs=["Call me at +1-202-555-0155", "clean water"])]
        catalog = server.phase2_incidents_from_posts(altered)
        self.assertEqual(catalog["p2-1"]["needs"], ["clean water"])


if __name__ == "__main__":
    unittest.main()
