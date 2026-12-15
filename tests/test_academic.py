"""Tests for the ETH academic-calendar feed parsing (no network)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from academic import load_calendar, parse_entries, semester_calendar  # noqa: E402


def entry(series, title, dates):
    return {
        "classification": {"series-id": series},
        "content": {"title-en": title},
        "date-time-indication": {"date-with-times-array": [{"date": d} for d in dates]},
    }


FEED = {"entry-array": [
    entry(370, "Start of Spring semester", ["2027-02-22", "2028-02-21"]),
    entry(370, "End of Spring semester", ["2027-06-04", "2028-06-02"]),
    entry(370, "Start of Autumn semester", ["2027-09-20"]),
    entry(370, "End of Autumn semester", ["2027-12-23"]),
    entry(368, " Week after Easter (no classes)",
          [f"2027-03-{d}" for d in range(26, 32)] + [f"2027-04-0{d}" for d in range(1, 5)]),
    entry(368, "Sechseläuten (Local Spring festival/holday in Zurich): no classes from 12.00 h",
          ["2027-04-19"]),
    entry(368, "Whitsuntide (Monday no classes)", ["2027-05-16", "2027-05-17", "2028-06-04"]),
    entry(368, "Christmas Eve (December 24, 2027)", ["2027-12-24"]),
    entry(369, "Swiss national day", ["2027-08-01"]),
    entry(249, "Teaching Commission", ["2027-03-01"]),
]}


class AcademicCalendarTest(unittest.TestCase):
    def setUp(self):
        self.entries = parse_entries(FEED)

    def test_only_relevant_series(self):
        self.assertEqual({e["series"] for e in self.entries}, {368, 370})

    def test_spring_semester(self):
        cal = semester_calendar(self.entries, "FS27")
        self.assertEqual((cal["classes_start"], cal["classes_end"], cal["status"]),
                         ("2027-02-22", "2027-06-04", "official"))
        breaks = {b["name"]: b for b in cal["breaks"]}
        self.assertEqual((breaks["Week after Easter"]["start"], breaks["Week after Easter"]["end"]),
                         ("2027-03-26", "2027-04-04"))
        self.assertEqual(breaks["Sechseläuten"]["from"], "12:00")
        self.assertEqual(breaks["Whitsuntide"]["end"], "2027-05-17")

    def test_breaks_outside_lectures_ignored(self):
        cal = semester_calendar(self.entries, "HS27")
        self.assertEqual(cal["classes_end"], "2027-12-23")
        self.assertEqual(cal["breaks"], [])  # Christmas Eve is after the last lecture day

    def test_spring_without_breaks_is_partial(self):
        self.assertEqual(semester_calendar(self.entries, "FS28")["status"], "partial")

    def test_unpublished_semester_is_estimated(self):
        cal = semester_calendar(self.entries, "HS29")
        self.assertEqual((cal["classes_start"], cal["classes_end"], cal["status"]),
                         ("2029-09-17", "2029-12-21", "provisional"))

    def test_cache_and_offline(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "calendar.json"
            cal, msg = load_calendar(["FS27"], cache_path=path, offline=False,
                                     refresh=False, fetch=lambda: self.entries)
            self.assertIsNone(msg)
            self.assertEqual(cal["FS27"]["status"], "official")
            self.assertTrue(json.loads(path.read_text())["entries"])

            def boom():
                raise OSError("no network")
            cal, msg = load_calendar(["FS27"], cache_path=path, offline=False,
                                     refresh=True, fetch=boom)
            self.assertIn("using cache", msg)
            self.assertEqual(cal["FS27"]["classes_end"], "2027-06-04")


if __name__ == "__main__":
    unittest.main()
