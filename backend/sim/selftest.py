"""Run from the repo root: .venv\\Scripts\\python.exe -m backend.sim.selftest"""
import json
import time

import numpy as np
from scipy.signal import butter, hilbert, sosfiltfilt, welch

from . import CATALOG, SCENARIOS, Environment
from .sources import rotation_hz

BANDS = [(20, 200), (200, 800), (800, 2000), (2000, 5000), (5000, 9000), (9000, 14000)]
BEARINGS = {"fan": (3.57, 3500), "pump": (3.05, 2800), "gearbox": (4.1, 4500), "wheel": (7.2, 3000)}


def db(x):
    return 20 * np.log10(np.sqrt(np.mean(np.square(x, dtype=float))) + 1e-12)


def bands(x, sr):
    f, p = welch(x, sr, nperseg=4096)
    return np.array([10 * np.log10(p[(f >= lo) & (f < hi)].sum()) for lo, hi in BANDS])


def check(audio):
    for x in audio.values():
        assert x.dtype == np.float32 and np.isfinite(x).all() and np.abs(x).max() < 0.95


def envelope_peak(x, sr, rate, resonance):
    """Envelope-spectrum peak near `rate`, in dB over the local median."""
    y = sosfiltfilt(butter(3, [resonance * 0.8, resonance * 1.25], "bandpass", fs=sr, output="sos"), x)
    e = np.abs(hilbert(y))
    spec = np.abs(np.fft.rfft((e - e.mean()) * np.hanning(len(e))))
    off = np.abs(np.fft.rfftfreq(len(e), 1 / sr) - rate)
    return 20 * np.log10(spec[off < 0.012 * rate + 0.5].max() / np.median(spec[off < 0.3 * rate]))


def peak_hz(x, sr, lo, hi):
    spec, f = np.abs(np.fft.rfft(x * np.hanning(len(x)))), np.fft.rfftfreq(len(x), 1 / sr)
    keep = (f > lo) & (f < hi)
    return f[keep][spec[keep].argmax()]


def test_scenario(scenario):
    spec = scenario["spec"]
    sr = spec["sample_rate"]
    Environment(spec).record(0.1)  # fill the filter design cache
    env = Environment(spec, seed=1)
    start = time.perf_counter()
    clean = env.record(2.0)
    elapsed = time.perf_counter() - start
    check(clean)
    print(f"\n== {scenario['id']}: 2 s rendered in {elapsed * 1000:.0f} ms, "
          + ", ".join(f"{m} {db(x):.1f} dBFS" for m, x in clean.items()))
    assert elapsed < 0.5
    print(f"{'component / fault':27}{'fault dB':>9}{'envelope dB':>13}  {'mic RMS dBFS':16}band change at nearest mic: "
          + " ".join(f"{lo}-{hi}" for lo, hi in BANDS))
    tested = set()
    for c in spec["components"]:
        if c["type"] in tested:
            continue
        tested.add(c["type"])
        solo = {**spec, "components": [c], "ambient": {"level_db": -120}}
        mic = min(spec["mics"], key=lambda m: np.linalg.norm(np.subtract(m["position"], c["position"])))["id"]
        healthy = Environment(solo, seed=1).record(10.0)[mic]
        for fault in CATALOG[c["type"]]["faults"]:
            faulty = Environment(spec, seed=1)
            faulty.inject_fault(c["id"], fault, 0.5)
            audio = faulty.record(2.0)
            check(audio)
            # Same seed, so the difference of two runs is exactly the fault.
            broken = Environment(solo, seed=1)
            broken.inject_fault(c["id"], fault, 0.5)
            level = db(broken.record(10.0)[mic].astype(float) - healthy) - db(healthy)
            envelope = ""
            if fault == "bearing_wear":
                order, resonance = BEARINGS[c["type"]]
                rate = order * rotation_hz(c["type"], {**CATALOG[c["type"]]["params"], **c["params"]})
                before, after = (envelope_peak(x[mic], sr, rate, resonance) for x in (clean, audio))
                envelope = f"{before:.0f} -> {after:.0f}"
            change = bands(audio[mic], sr) - bands(clean[mic], sr)
            rms = " ".join(f"{db(x):.1f}" for x in audio.values())
            print(f"{c['id'] + ' / ' + fault:27}{level:9.1f}{envelope:>13}  {rms:16}"
                  + " ".join(f"{d:+6.1f}" for d in change))
            assert -18.5 < level < -9.5, (c["id"], fault, level)


def test_api():
    spec = SCENARIOS["server_rack"]["spec"]
    sr = spec["sample_rate"]

    a, b = Environment(spec, seed=5), Environment(spec, seed=5)
    a.inject_random_fault()
    b.inject_random_fault()
    assert a.ground_truth() == b.ground_truth() and len(a.ground_truth()) == 1
    for _ in range(2):
        x, y = a.record(0.5), b.record(0.5)
        assert all(np.array_equal(x[m], y[m]) for m in x)
    c = Environment(spec, seed=5)
    before = json.dumps(c.describe())
    c.inject_fault("fan1", "imbalance")
    assert json.dumps(c.describe()) == before, "describe() leaks faults"
    c.clear_faults()
    assert c.ground_truth() == []

    for s in SCENARIOS.values():  # all faults at full severity across the control range
        env = Environment(s["spec"], seed=2)
        for comp in s["spec"]["components"]:
            for fault in CATALOG[comp["type"]]["faults"]:
                env.inject_fault(comp["id"], fault, 1.0)
        for speed in (0.3, 1.0, 1.5):
            for comp in s["spec"]["components"]:
                env.set_component(comp["id"], speed=speed, load=speed)
            assert all(np.isfinite(x).all() and np.abs(x).max() <= 1 for x in env.record(1.0).values())

    env = Environment(spec, seed=3)
    for comp in spec["components"]:
        env.set_component(comp["id"], on=False)
    quiet = env.record(2.0)
    print("\nall off:", ", ".join(f"{m} {db(x):.1f} dBFS" for m, x in quiet.items()))
    assert all(db(x) < -47 for x in quiet.values())
    for event in ("rain", "hvac", "speech", "traffic"):
        env.set_ambient_event(event, True)
        assert env.ambient_events() == [event]
        audio = env.record(4.0)
        check(audio)
        assert np.array_equal(audio["m1"], audio["m2"])
        print(f"event {event}: {db(audio['m1']):.1f} dBFS")
        env.set_ambient_event(event, False)

    env.set_component("fan1", on=True)
    blade = 2800 / 60 * 7
    for speed in (1.0, 0.7, 1.3):
        assert env.set_component("fan1", speed=speed)["speed"] == speed
        got = peak_hz(env.record(2.0)["m2"], sr, 100, 600)
        assert abs(got / (blade * speed) - 1) < 0.015, (speed, got)

    # Block boundaries must not click: compare sample steps there with those elsewhere.
    tonal = {**spec, "components": [spec["components"][6]], "ambient": {"level_db": -120}}
    env = Environment(tonal, seed=4)
    blocks = [env.record(0.1)["m2"] for _ in range(50)]
    steps = np.abs(np.diff(np.concatenate(blocks)))
    edges = steps[len(blocks[0]) - 1::len(blocks[0])]
    print(f"mean step at block edges / elsewhere: {edges.mean() / steps.mean():.2f}")
    assert edges.mean() < 1.6 * steps.mean()


if __name__ == "__main__":
    for scenario in SCENARIOS.values():
        test_scenario(scenario)
    test_api()
    print("\nOK")
