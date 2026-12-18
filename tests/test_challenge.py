"""Speed challenge: checker decisions, real simulated runs, replay, API order and label privacy."""
import copy, io, json, sys, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import agent, challenge, dsp, receipt, site, verify
from backend.app import app, runs

SR, N = 32000, 64000


def parent(rpm=3190, kind="fan", control_rpm=2800):
    spec = dict(components=[dict(id=kind+"1", type=kind, params=dict(rpm=rpm)),
                            dict(id=kind+"2", type=kind, params=dict(rpm=control_rpm))])
    return dict(family="rack", spec=spec, sr=SR, id=kind+"1", kind=kind, mic="m1", control=kind+"2", rpm=rpm)


def impacts(seed, *rates):
    """Jittered ringing impacts at each rate, in seeded white noise."""
    rng = np.random.default_rng(seed)
    t = np.arange(400)/SR
    ring = np.exp(-t/.0012)*np.sin(2*np.pi*3500*t)
    x = rng.normal(size=N)*.02
    for hz in rates:
        period = SR/hz
        hits = np.arange(period, N-period, period)
        hits = (hits+rng.normal(size=len(hits))*.01*period).astype(int)
        train = np.zeros(N)
        train[hits] = .4
        x += np.convolve(train, ring)[:N]
    return x.astype("float32")


def trio(base, shift, control):
    return {f"{name}_{i}": impacts(i, *rates) for i in range(3)
            for name, rates in (("base", base), ("shift", shift), ("control", control))}


def simulated(seed, asset="rack", target=3):
    layout = site.Layout(groups=[site.Group(type="pump", count=3, rpm=1500), site.Group(type="fan", count=2)]) \
        if asset == "plant" else None
    cfg = SimpleNamespace(asset=asset, case="bearing", rain=False, provider="local", note="", index=0,
                          target=target, fans=6, rpm=0, layout=layout)
    locked, kept = [], []
    with mock.patch.object(agent.secrets, "randbits", return_value=seed):
        plan, audio, verdict, truth, play = agent.judge(
            cfg, lambda *a: None, lambda p, text: locked.append(verify.digest(p)), keep=kept.append)
    return SimpleNamespace(plan=plan, audio=audio, verdict=verdict, truth=truth, play=play,
                           lock=locked[0], capture=kept[0])


class Checker(unittest.TestCase):
    def setUp(self):
        self.plan = challenge.prepare(parent(), "0"*64, .8, 0)
        self.f0, self.f1 = self.plan["original_hz"], self.plan["predicted_hz"]

    def status(self, *conditions):
        return challenge.check(trio(*conditions), self.plan)["status"]

    def test_moving_line_is_supported(self):
        out = challenge.check(trio([self.f0], [self.f1], [self.f0]), self.plan)
        self.assertEqual(out["status"], "supported")
        self.assertLessEqual(abs(out["measured_hz"]["shift"]-self.f1), 3)
        self.assertLessEqual(abs(out["measured_hz"]["base"]-self.f0), 3)

    def test_fixed_line_falsifies_prediction(self):
        self.assertEqual(self.status([self.f0], [self.f0], [self.f0]), "refuted")

    def test_abstains_without_a_clean_answer(self):
        cases = dict(noise=([], [], []),
                     both_lines=([self.f0], [self.f0, self.f1], [self.f0]),
                     wrong_frequency=([self.f0], [.68*self.f0], [self.f0]),
                     control_moves_it=([self.f0], [self.f1], [self.f1]),
                     line_vanishes=([self.f0], [], [self.f0]))
        for name, conditions in cases.items():
            with self.subTest(name):
                self.assertEqual(self.status(*conditions), "inconclusive")

    def test_silence_abstains(self):
        audio = {f"{c}_{i}": np.zeros(N, "float32") for c in challenge.CONDITIONS for i in range(3)}
        self.assertEqual(challenge.check(audio, self.plan)["status"], "inconclusive")

    def test_metric_matches_original_checker(self):
        x = impacts(4, self.f0)
        self.assertAlmostEqual(challenge.prominence(*challenge.envelope(x, SR, "fan"), self.f0),
                               dsp.envelope_peak_db(x, SR, 2800, 4375, self.f0), places=6)

    def test_prediction_is_rpm_times_order(self):
        self.assertAlmostEqual(self.f0, 3190/60*3.57, places=2)
        self.assertAlmostEqual(self.f1, .8*3190/60*3.57, places=2)

    def test_named_machine_speed_is_used_after_group_probe(self):
        plan = parent()
        plan["rpm"] = 3150  # speed of a surveyed peer
        self.assertEqual(challenge.prepare(plan, "0"*64, .9, 0)["rpm"], 3190)

    def test_unsafe_or_unresolvable_speeds_are_refused(self):
        for plan, multiplier in ((parent(rpm=4800), 1.15), (parent(control_rpm=4800), 1.15),
                                 (parent(rpm=450), .9), (parent(), .5)):
            with self.assertRaises(ValueError):
                challenge.prepare(plan, "0"*64, multiplier, 0)
        with self.assertRaises(ValueError):
            challenge.prepare(parent(), "0"*64, .8, challenge.MAX_TRIALS)

    def test_capture_cannot_start_with_a_changed_plan(self):
        lock, capture = verify.digest(self.plan), mock.Mock()
        with self.assertRaises(ValueError):
            challenge.measure({**self.plan, "multiplier": .9}, lock, capture)
        capture.assert_not_called()


class Replay(unittest.TestCase):
    def setUp(self):
        plan = challenge.prepare(parent(), "0"*64, .8, 0)
        f0, f1 = plan["original_hz"], plan["predicted_hz"]
        self.audio = trio([f0], [f1], [f0])
        self.cert = challenge.create(plan, verify.digest(plan), self.audio, 1, 2)

    def test_export_round_trip(self):
        cert, audio = challenge.read_bundle(io.BytesIO(challenge.bundle(self.cert, self.audio)))
        self.assertTrue(challenge.replay(cert, audio)["ok"])

    def test_changes_are_rejected(self):
        audio = {**self.audio, "shift_0": self.audio["shift_0"].copy()}
        audio["shift_0"][0] += np.float32(.001)
        self.assertEqual(challenge.replay(self.cert, audio)["error"], "PCM changed")
        for path, value in ((("plan", "multiplier"), .9), (("verdict", "status"), "refuted"), (("version",), "0")):
            bad = copy.deepcopy(self.cert)
            item = bad
            for key in path[:-1]:
                item = item[key]
            item[path[-1]] = value
            with self.subTest(path):
                self.assertFalse(challenge.replay(bad, self.audio)["ok"])


class SimulatedRuns(unittest.TestCase):
    def test_rack_and_site_lines_follow_speed(self):
        for asset, target, seed in (("rack", 3, 1), ("rack", 5, 2), ("plant", 2, 3)):
            run = simulated(seed, asset, target)
            self.assertEqual(run.verdict["status"], "supported")
            for trial, option in enumerate(o for o in challenge.options(run.plan) if o["available"]):
                with self.subTest(asset=asset, seed=seed, multiplier=option["multiplier"]):
                    plan = challenge.prepare(run.plan, run.lock, option["multiplier"], trial)
                    audio = challenge.measure(plan, verify.digest(plan), run.capture)
                    out = challenge.check(audio, plan)
                    self.assertEqual(out["status"], "supported", out["detail"])
                    # New seeds: no challenge recording may repeat original audio.
                    self.assertFalse(set(verify.manifest(audio).values()) & set(verify.manifest(run.audio).values()))

    def test_ignored_speed_command_is_falsified(self):
        run = simulated(1)
        plan = challenge.prepare(run.plan, run.lock, .8, 0)
        audio = challenge.measure(plan, verify.digest(plan), lambda i, fault, off, speed: run.capture(i, fault, off))
        self.assertEqual(challenge.check(audio, plan)["status"], "refuted")


class Api(unittest.TestCase):
    def setUp(self):
        run = simulated(1)
        cert = receipt.create(run.plan, run.lock, run.audio, run.verdict, [])
        self.job = runs["speed"] = dict(status="done", cert=cert, audio=run.audio, truth=run.truth, play=run.play,
                                        events=[], commitment=run.lock, start=0, capture=run.capture)
        self.addCleanup(runs.pop, "speed", None)
        self.client = TestClient(app, base_url="http://localhost")
        self.url = "/api/runs/speed/challenge"

    def post(self, path, **body):
        return self.client.post(self.url+path, json=body)

    def test_full_flow(self):
        start = self.client.get(self.url).json()
        self.assertTrue(start["eligible"])
        self.assertEqual(start["attempts"], [])
        self.assertEqual(self.post("/measure", commitment="0"*64).status_code, 409)
        self.assertEqual(self.post("/lock", multiplier=.5).status_code, 400)
        locked = self.post("/lock", multiplier=.8).json()
        self.assertEqual(verify.digest(locked["plan"]), locked["commitment"])
        self.assertEqual(self.post("/measure", commitment="0"*64).status_code, 409)
        response = self.post("/measure", commitment=locked["commitment"])
        self.assertEqual(response.status_code, 200)
        done = response.json()
        self.assertEqual(done["plan"], locked["plan"])
        self.assertEqual(done["verdict"]["status"], "supported")
        # A lock can be used once.
        self.assertEqual(self.post("/measure", commitment=locked["commitment"]).status_code, 409)
        self.assertTrue(self.post("/1/replay").json()["ok"])
        self.assertFalse(self.post("/1/replay?tamper=true").json()["ok"])
        for name in ("base_0", "shift_0", "control_0"):
            self.assertEqual(self.client.get(f"{self.url}/1/clip/{name}").content[:4], b"RIFF")
        cert, audio = challenge.read_bundle(io.BytesIO(self.client.get(self.url+"/1/evidence").content))
        self.assertTrue(challenge.replay(cert, audio)["ok"])
        self.assertEqual(self.client.get(self.url+"/2/evidence").status_code, 404)
        self.assertEqual(len(self.client.get(self.url).json()["attempts"]), 1)

    def test_hidden_state_is_not_exposed(self):
        locked = self.post("/lock", multiplier=.8).json()
        for payload in (locked, self.client.get(self.url).json(), self.client.get("/api/runs/speed").json()):
            words = json.dumps(payload)
            for secret in ("truth", "capture", "bearing_wear", "\"seed\""):
                self.assertNotIn(secret, words)

    def test_unsupported_run_cannot_be_challenged(self):
        self.job["cert"] = {**self.job["cert"], "verdict": {**self.job["cert"]["verdict"], "status": "inconclusive"}}
        self.assertFalse(self.client.get(self.url).json()["eligible"])
        self.assertEqual(self.post("/lock", multiplier=.8).status_code, 409)


if __name__ == "__main__":
    unittest.main()
