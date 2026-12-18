"""Auscult tests: verification, replay, tamper, abstention, setup bounds, planner budget."""
import copy, json, math, subprocess, sys, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import agent, planner, rail, receipt, site, verify
from backend.app import app,runs


def run(case="track", rain=False, seed=1):
    cfg = SimpleNamespace(asset="rail", case=case, rain=rain, provider="local", note="", index=0)
    locked = []
    with mock.patch.object(agent.secrets, "randbits", return_value=seed):
        out = agent.judge(cfg, lambda *a: None, lambda plan, text: locked.append(verify.digest(plan)))
    return out, locked[0]


def noise(n, seed, amp=.01):
    return (np.random.default_rng(seed).normal(size=n) * amp).astype("float32")


class RailVerification(unittest.TestCase):
    def test_digest_is_canonical(self):
        self.assertEqual(verify.digest({"a": 1, "b": [2]}), verify.digest({"b": [2], "a": 1}))
        self.assertNotEqual(verify.digest({"a": 1}), verify.digest({"a": 2}))

    def test_known_faults_are_attributed_across_covariates(self):
        for seed, rain in ((1, False), (2, True), (3, False)):
            for case in ("track", "wheel"):
                with self.subTest(seed=seed, rain=rain, case=case):
                    (_, _, verdict, truth, _), _ = run(case, rain, seed)
                    self.assertEqual(verdict["status"], "supported")
                    self.assertEqual(verdict["id"], truth["id"])

    def test_clean_and_transient_are_not_attributed(self):
        for seed, rain in ((1, False), (2, True), (3, True)):
            for case in ("clean", "transient"):
                with self.subTest(seed=seed, rain=rain, case=case):
                    (_, _, verdict, truth, _), _ = run(case, rain, seed)
                    self.assertNotEqual(verdict["status"], "supported")
                    self.assertIsNone(verdict["id"])
                    self.assertIsNone(truth["id"])

    def test_covariates_vary(self):
        _, meta, _ = rail.generate(1, "clean", True)
        self.assertGreater(len({m["speed"] for m in meta}), 5)
        self.assertGreater(len({m["temp"] for m in meta}), 5)
        self.assertEqual({m["rain"] for m in meta}, {0, 1})

    def test_same_seed_is_deterministic(self):
        (_, a1, v1, _, _), l1 = run("wheel", seed=7)
        (_, a2, v2, _, _), l2 = run("wheel", seed=7)
        self.assertEqual(l1, l2)
        self.assertEqual(verify.manifest(a1), verify.manifest(a2))
        self.assertEqual(verify.digest(v1), verify.digest(v2))


class ReplayAndTamper(unittest.TestCase):
    def setUp(self):
        (self.plan, self.audio, verdict, self.truth, self.play), lock = run("track", seed=5)
        self.cert = receipt.create(self.plan, lock, self.audio, verdict, [])
        self.client = TestClient(app, base_url="http://localhost")
        runs["t"] = dict(status="done", cert=self.cert, audio=self.audio, truth=self.truth,
                             play=self.play, events=[], commitment=lock, start=0)
        self.addCleanup(runs.pop, "t", None)

    def test_clean_replay_matches(self):
        out = receipt.replay(self.cert, self.audio)
        self.assertTrue(out["ok"])
        self.assertEqual(out["count"], len(self.audio))

    def test_tampered_audio_is_rejected(self):
        changed = dict(self.audio)
        key = next(iter(changed))
        changed[key] = changed[key].copy()
        changed[key][0] += np.float32(.05)
        out = receipt.replay(self.cert, changed)
        self.assertFalse(out["ok"])
        self.assertNotIn("verdict", out)

    def test_tampered_plan_or_version_is_rejected(self):
        bad = copy.deepcopy(self.cert)
        bad["plan"]["id"] = "T9"
        self.assertFalse(receipt.replay(bad, self.audio)["ok"])
        bad = copy.deepcopy(self.cert)
        bad["version"] = "0"
        self.assertFalse(receipt.replay(bad, self.audio)["ok"])

    def test_tampered_verdict_is_rejected(self):
        bad = copy.deepcopy(self.cert)
        bad["verdict"]["status"] = "nominal"
        self.assertFalse(receipt.replay(bad, self.audio)["ok"])

    def test_api_replay_and_reveal(self):
        self.assertTrue(self.client.post("/api/runs/t/replay").json()["ok"])
        self.assertFalse(self.client.post("/api/runs/t/replay?tamper=true").json()["ok"])
        self.assertIs(self.client.get("/api/runs/t/reveal").json()["match"], True)
        self.assertEqual(self.client.get("/api/runs/missing/reveal").status_code, 404)


class FieldInjectionAndSilence(unittest.TestCase):
    plan = dict(family="field", method="spectral", sr=16000, top=3, band=[300, 4000])

    def verdict(self, sample):
        audio = {f"ref{i}": noise(64000, i) for i in range(5)}
        audio["sample"] = sample
        return verify.verify(audio, self.plan)

    def test_injected_tone_is_detected_and_clean_is_not(self):
        t = np.arange(128000) / 16000
        tone = (noise(128000, 9) + .2 * np.sin(2 * np.pi * 1500 * t)).astype("float32")
        self.assertEqual(self.verdict(tone)["status"], "supported")
        self.assertNotEqual(self.verdict(noise(128000, 10))["status"], "supported")

    def test_silence_abstains(self):
        self.assertEqual(self.verdict(np.zeros(128000, "float32"))["status"], "inconclusive")


class SetupBounds(unittest.TestCase):
    def layout(self, kind, count, mics, size, rpm=0):
        return site.Layout(groups=[site.Group(type=kind, count=count, rpm=rpm)], mics=mics, width=size, depth=size)

    def test_minimum_and_maximum_layouts(self):
        for count, mics, size in ((2, 1, 3), (12, 4, 100)):
            spec = site.design(self.layout("fan", count, mics, size))
            with self.subTest(count=count):
                self.assertEqual(len(spec["components"]), count)
                self.assertEqual(len({c["id"] for c in spec["components"]}), count)
                self.assertEqual(len(spec["mics"]), mics)
                self.assertEqual(spec["search"], math.comb(24, mics))
                for item in spec["components"] + spec["mics"]:
                    self.assertTrue(0 <= item["position"][0] <= size and 0 <= item["position"][1] <= size)

    def test_out_of_range_inputs_raise(self):
        with self.assertRaises(ValueError):
            site.design(self.layout("pump", 1, 1, 10))
        with self.assertRaises(ValueError):
            site.design(self.layout("pump", 2, 1, 10, rpm=200))
        for kw in (dict(mics=5), dict(width=2), dict(depth=101)):
            with self.assertRaises(ValueError):
                site.Layout(groups=[site.Group(type="pump", count=2)], **kw)
        with self.assertRaises(ValueError):
            site.Group(type="pump", count=13)

    def test_configure_local_branches(self):
        plant = site.configure("3 pumps and 2 fans in 20 x 10 m with 3 mics", "pump", "local")
        self.assertEqual(plant["asset"], "plant")
        self.assertEqual(plant["source"], "local")
        self.assertEqual(sum(g["count"] for g in plant["layout"]["groups"]), 5)
        self.assertEqual(len(plant["spec"]["mics"]), 3)
        self.assertNotEqual(site.configure("one pump", "fan", "local")["asset"], "plant")

    def test_api_validation(self):
        client = TestClient(app, base_url="http://localhost")
        self.assertEqual(client.post("/api/setup", json=dict(note="2 pumps", provider="local")).status_code, 200)
        self.assertEqual(client.post("/api/setup", json=dict(note="13 pumps", provider="local")).status_code, 422)
        for body in (dict(asset="plant", provider="local"), dict(asset="rack", case="bearing", rpm=1000, provider="local"),
                     dict(asset="pump", case="bogus", provider="local")):
            self.assertEqual(client.post("/api/runs", json=body).status_code, 400)


class PlannerLimits(unittest.TestCase):
    default = {"id": "a", "reason": "r"}

    def propose(self, calls=0, **invoke):
        with mock.patch.dict(planner.STATE, calls=calls), mock.patch.dict(planner.COOLDOWN, {}, clear=True), \
                mock.patch.object(planner, "status", return_value={"providers": ["grok"]}), \
                mock.patch.object(planner, "invoke", **invoke) as inv:
            return planner.propose("grok", "t", {}, self.default), inv, dict(planner.COOLDOWN)

    def test_budget_cutoff_skips_cli(self):
        out, inv, _ = self.propose(calls=planner.CAP, return_value={"id": "b"})
        self.assertEqual(out, (self.default, "local"))
        inv.assert_not_called()

    def test_timeout_falls_back_and_cools_down(self):
        out, inv, cool = self.propose(side_effect=subprocess.TimeoutExpired("grok", 18))
        self.assertEqual(out, (self.default, "local"))
        inv.assert_called_once()
        self.assertGreater(cool["grok"], time.time())

    def test_answer_is_type_checked(self):
        out, _, cool = self.propose(return_value={"id": "b", "reason": 5})
        self.assertEqual(out, ({"id": "b", "reason": "r"}, "grok"))
        self.assertEqual(cool, {})

    def test_invoke_parsing_errors_and_rate_limit(self):
        def proc(stdout, code=0):
            return mock.patch.object(planner.subprocess, "run", return_value=SimpleNamespace(stdout=stdout, returncode=code))
        with mock.patch.object(planner, "binary", return_value="exe"), mock.patch.dict(planner.COOLDOWN, {}, clear=True):
            with proc('noise {"a": 2} tail'):
                self.assertEqual(planner.invoke("grok", "p"), {"a": 2})
            with proc("{}", 2), self.assertRaises(ValueError):
                planner.invoke("grok", "p")
            with mock.patch.object(planner.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 18)), \
                    self.assertRaises(subprocess.TimeoutExpired):
                planner.invoke("grok", "p")


if __name__ == "__main__":
    unittest.main()

