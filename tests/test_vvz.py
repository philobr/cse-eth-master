"""Parser tests against saved VVZ markup: `python -m unittest discover tests`."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
import vvz  # noqa: E402

FX = Path(__file__).resolve().parent / "fixtures"


def fx(name):
    return (FX / name).read_text(encoding="utf-8")


class ParseTests(unittest.TestCase):
    def test_semkez(self):
        self.assertEqual(vvz.semkez("HS26"), "2026W")
        self.assertEqual(vvz.semkez("FS27"), "2027S")

    def test_semesters(self):
        sems = vvz.parse_semesters(fx("search_2027S.html"))
        self.assertIn("2027S", sems)
        self.assertNotIn("2027W", sems)

    def test_search_prefix(self):
        hits = vvz.parse_search(fx("search_2027S.html"), "401-3667")
        self.assertEqual([h["code"] for h in hits], ["401-3667-27L"])
        self.assertEqual(hits[0]["lerneinheit_id"], "207412")

    def test_unit_parts_and_groups(self):
        u = vvz.parse_unit(fx("unit_pc3_2027S.html"))
        self.assertEqual([p["type"] for p in u["parts"]], ["V", "U", "A"])
        v, ex, a = u["parts"]
        self.assertEqual(v["lv_id"], "1574279")
        self.assertEqual(v["slots"][0], {"day": "Mon", "date": None, "start": "07:45",
                                         "end": "08:30", "room": "HCI J 7"})
        self.assertEqual(v["lecturers"], "F. Merkt, U. Hollenstein")
        # empty day cell continues the previous day
        self.assertEqual([s["day"] for s in ex["slots"]], ["Tue", "Tue", "Tue", "Wed"])
        self.assertEqual([g["name"] for g in ex["groups"]], ["G-01", "G-02", "G-06", "G-08"])
        self.assertEqual(ex["groups"][3]["slots"][0]["day"], "Wed")
        self.assertEqual(a["slots"], [])
        self.assertIn("Project work", a["comment"])
        self.assertEqual(a["title"], "Physikalische Chemie III")

    def test_course_dates_weekly_and_oneoff(self):
        s = vvz.parse_course_dates(fx("dates_casestudies_2026W.html"), "2026W")
        self.assertEqual(len(s), 3)
        self.assertEqual(s[0]["rooms"], ["HG D 1.2", "HG D 16.2"])
        self.assertEqual(s[0]["interval"], 1)
        self.assertEqual(s[0]["dates"][0], "2026-09-15")
        self.assertEqual(s[1]["dates"], ["2026-10-20"])
        self.assertEqual((s[1]["day"], s[1]["interval"], s[1]["start"]), ("Tue", 0, "16:15"))

    def test_course_dates_biweekly(self):
        s = vvz.parse_course_dates(fx("dates_bigdata_u_2027S.html"), "2027S")
        self.assertEqual(s[0]["rooms"], ["ETZ J 91", "ML H 34.3", "NO C 44", "NO E 11"])
        self.assertEqual(s[0]["interval"], 1)
        self.assertEqual(s[1]["interval"], 2)

    def test_autumn_dates_roll_into_next_year(self):
        html = fx("dates_casestudies_2026W.html").replace("15.12.</td>", "15.12.; 12.01.</td>", 1)
        s = vvz.parse_course_dates(html, "2026W")
        self.assertEqual(s[0]["dates"][-1], "2027-01-12")

    def test_load_semester_never_raises(self):
        class Broken(vvz.VVZClient):
            def semesters(self):
                raise vvz.VVZError("offline")
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            data = vvz.load_semester("HS27", {"x": "529-0003-01L"}, Path(d), client=Broken())
        self.assertIsNone(data["available"])
        self.assertIn("could not be reached", data["message"])


if __name__ == "__main__":
    unittest.main()
