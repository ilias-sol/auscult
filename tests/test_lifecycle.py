import unittest

from backend import lifecycle


class LifecycleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = lifecycle.run()
        cls.kinds = [e["kind"] for e in cls.result["log"]]
        cls.week = {e["kind"]: e["week"] for e in cls.result["log"]}

    def test_drift_updates_the_twin_and_a_fault_does_not(self):
        self.assertEqual(self.kinds, ["commission", "update", "case", "verdict", "close"])
        story = self.result["story"]
        self.assertGreaterEqual(self.week["update"], story["drift"])
        self.assertTrue(story["wear"] <= self.week["case"] < story["repair"] <= self.week["close"])

    def test_case_starts_an_investigation_that_names_the_machine(self):
        found = next(e for e in self.result["log"] if e["kind"] == "verdict")
        self.assertEqual((found["status"], found["id"]), ("supported", self.result["story"]["machine"]))

    def test_twin_is_frozen_while_a_case_is_open(self):
        versions = {w["twin"] for w in self.result["weeks"] if self.week["case"] <= w["week"] < self.week["close"]}
        self.assertEqual(len(versions), 1)


if __name__ == "__main__":
    unittest.main()
