"""Tests for config loading (short course entries) and VVZ category mapping."""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from catalog import eligible_from_offered  # noqa: E402
from model import load_plan  # noqa: E402

CSE = "Computational Science and Engineering Master"

CONFIG = """
master_start = "HS26"
semesters = ["HS26", "FS27"]
specialization = "Chemistry"

[[courses]]
number = "529-0004-01L"
semester = "HS26"
status = "planned"

[[courses]]
number = "401-4656-21L"
semester = "HS26"
status = "taking"

[[courses]]
number = "252-0237-00L"
semester = "FS27"
ta = true

[[courses]]
number = "401-0000-00L"
semester = "FS27"
status = "planned"
counted_as = "elective"
title = "Own title"
"""

FACTS = {
    "529-0004-01L": {"title": "Classical Simulation", "credits": 6,
                     "eligible": ["specialization:Chemistry", "elective"]},
    "401-4656-21L": {"title": "AI in the Sciences", "credits": 6,
                     "eligible": ["core", "elective"]},
    "252-0237-00L": {"title": "COOP", "credits": 8, "eligible": ["elective"]},
    "401-0000-00L": {"title": "VVZ title", "credits": 4, "eligible": ["elective"]},
}


class EligibleTest(unittest.TestCase):
    def test_mapping(self):
        rows = [
            ("Chemistry Master", "Computational Chemistry"),
            (CSE, "Core Courses (continued)"),
            (CSE, "Robotics"),
            (CSE, "Electives"),
        ]
        self.assertEqual(
            eligible_from_offered(rows), ["core", "specialization:Robotics", "elective"]
        )

    def test_science_in_perspective(self):
        rows = [("Science in Perspective", "Law")]
        self.assertEqual(eligible_from_offered(rows), ["science_in_perspective"])

    def test_not_in_cse(self):
        self.assertEqual(eligible_from_offered([("Physics Master", "Core Courses")]), [])


class LoadPlanTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        (self.root / "config.toml").write_text(CONFIG, encoding="utf-8")
        self.lookups = []

    def tearDown(self):
        self.dir.cleanup()

    def lookup(self, number, code, slot):
        self.lookups.append((number, slot))
        return dict(FACTS.get(number, {}))

    def plan(self):
        _, courses = load_plan(self.root, self.lookup)
        return {c.number: c for c in courses}

    def test_short_entries(self):
        c = self.plan()
        spec = c["529-0004-01L"]
        self.assertEqual(spec.title, "Classical Simulation")
        self.assertEqual(spec.planned_semester, "HS26")
        self.assertEqual(spec.counted_as, "specialization:Chemistry")  # own field first
        self.assertEqual(c["401-4656-21L"].counted_as, "core")
        self.assertEqual(("529-0004-01L", "HS26"), self.lookups[0])

    def test_ta(self):
        ta = self.plan()["252-0237-00L"]
        self.assertEqual((ta.status, ta.eligible, ta.counted_as), ("teaching", [], ""))
        self.assertEqual(ta.validate(), [])

    def test_config_overrides_facts(self):
        c = self.plan()["401-0000-00L"]
        self.assertEqual((c.title, c.credits), ("Own title", 4))

    def test_file_layer(self):
        d = self.root / "courses"
        d.mkdir()
        (d / "529-0004-01L.toml").write_text(
            'number = "529-0004-01L"\ntitle = "From file"\ncredits = 7\n'
            'eligible = ["specialization:Chemistry"]\nnotes = "kept"\n',
            encoding="utf-8",
        )
        c = self.plan()["529-0004-01L"]
        self.assertEqual((c.title, c.credits, c.notes), ("From file", 7, "kept"))
        self.assertEqual(c.status, "planned")  # plan fields from the config
        self.assertNotIn("529-0004-01L", [n for n, _ in self.lookups])

    def test_unknown_course_is_reported(self):
        self.lookup = lambda *a: {}
        problems = self.plan()["529-0004-01L"].validate()
        self.assertTrue(any("not found in VVZ" in p for p in problems))

    def test_not_listed_for_cse(self):
        FACTS_BACKUP = dict(FACTS["529-0004-01L"])
        FACTS["529-0004-01L"]["eligible"] = []
        try:
            problems = self.plan()["529-0004-01L"].validate()
        finally:
            FACTS["529-0004-01L"] = FACTS_BACKUP
        self.assertTrue(any("doesn't list" in p for p in problems))


if __name__ == "__main__":
    unittest.main()
