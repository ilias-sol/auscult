import unittest

from backend import refine, site


class RefineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = site.Layout(groups=[dict(type="pump", count=2, rpm=1500), dict(type="fan", count=1, rpm=2800)], mics=2)
        cls.rounds = []
        cls.result = refine.run(cls.layout, "", "local", lambda entry, meta=None: cls.rounds.append(entry), 1000)

    def test_hidden_parameters_are_recovered(self):
        for row in self.result["table"]:
            self.assertEqual(row["fitted_count"], row["actual_count"], row)
            self.assertLess(abs(row["fitted"] - row["actual"]), 15, row)

    def test_only_improvements_are_kept(self):
        kept = [r["error"] for r in self.rounds if r["kept"]]
        self.assertEqual(kept, sorted(kept, reverse=True))
        self.assertLess(self.result["error"], self.result["first"])

    def test_confidence_follows_the_stated_limit(self):
        self.assertEqual(self.result["confident"], self.result["error"] <= self.result["floor"] * 1.25 + .005)

    def test_planner_never_sees_hidden_values(self):
        spec = site.design(self.layout)
        seen = refine.spectra(refine.record(spec, refine.hidden(spec, 5), 6))
        twin = refine.spectra(refine.record(spec, refine.nominal(spec), 7))
        keys = set(refine.clues(spec, refine.nominal(spec), seen, twin)[0])
        self.assertEqual(keys, {"machine", "expected_line_hz", "line_height_db", "loudness_error_db", "high_band_error_db"})


if __name__ == "__main__":
    unittest.main()
