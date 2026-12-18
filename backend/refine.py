"""Refine a digital twin until it sounds like the site.

The site is a simulator whose true parameters differ from the spec sheet and stay hidden. The twin starts from the
sheet. Each round a planner names one theory about the mismatch, code estimates the values from the fit clips, and the
change is kept only if the error on separate validation clips falls. A test clip set is opened once, at the end.
The target is the distance between two recordings of the site itself, because no twin can be closer than that.
"""
from copy import deepcopy
import random

import numpy as np
from scipy.signal import welch

from . import planner, site
from .sim import Environment

SECONDS, SR, OFFSET = 4, 32000, .7
COUNT = {"pump": "vanes", "fan": "blades", "gearbox": "teeth"}
USUAL = {"pump": [5, 6, 7], "fan": [5, 6, 7, 8, 9], "gearbox": [19, 21, 23, 25, 27]}
WEIGHTS = (.6, .3, .12)
MAX_ROUNDS, MARGIN, MIN_GAIN = 9, 1.15, .03
BANDS = [(1200 * 2 ** (i / 3), 1200 * 2 ** ((i + 1) / 3)) for i in range(10)]


def walk(spec):
    """One microphone beside each machine, as in a walk round the room with a phone."""
    out = deepcopy(spec)
    out["mics"] = [dict(id=c["id"], position=[c["position"][0] + OFFSET, *c["position"][1:]]) for c in spec["components"]]
    return out


def nominal(spec):
    return dict(rpm={c["id"]: float(c["params"]["rpm"]) for c in spec["components"]},
                count={k: {"pump": 6, "fan": 7, "gearbox": 23}[k] for k in {c["type"] for c in spec["components"]}},
                level={c["id"]: 0. for c in spec["components"]}, room=float(spec["ambient"]["level_db"]))


def hidden(spec, seed):
    """What the sheet leaves out: slip, blade counts, loudness and room noise."""
    rng, p = random.Random(seed), nominal(spec)
    for key in p["rpm"]:
        p["rpm"][key] *= 1 - rng.uniform(.01, .045)
        p["level"][key] = rng.uniform(-5, 5)
    for kind in sorted(p["count"]):
        p["count"][kind] = rng.choice(USUAL[kind])
    p["room"] += rng.choice([-1, 1]) * rng.uniform(4, 9)
    return p


def record(spec, p, seed, faults=None, placed=False):
    model = deepcopy(spec) if placed else walk(spec)
    model["ambient"] = {"level_db": p["room"]}
    for c in model["components"]:
        c["params"] = {"rpm": p["rpm"][c["id"]], COUNT[c["type"]]: p["count"][c["type"]]}
    env = Environment(model, seed=seed)
    for key, db in p["level"].items():
        env._components[key].level *= 10 ** (db / 20)
    for key, severity in (faults or {}).items():
        env.inject_fault(key, "bearing_wear", severity)
    return env.record(SECONDS)


def spectra(audio):
    """Per clip: dB at 1 Hz steps, plus third-octave levels above 1.2 kHz."""
    out = {}
    for key, x in audio.items():
        f, power = welch(x, SR, nperseg=SR)
        smooth = np.convolve(power, np.ones(5) / 5, "same")
        coarse = [10 * np.log10(power[(f >= lo) & (f < hi)].mean() + 1e-20) for lo, hi in BANDS]
        out[key] = dict(fine=10 * np.log10(smooth[:1200] + 1e-20), raw=10 * np.log10(power[:1600] + 1e-20),
                        coarse=np.array(coarse))
    return out


def distance(a, b):
    """RMS spectral difference in dB, averaged over clips. Low and high bands count equally."""
    return float(np.mean([np.sqrt((np.mean((a[k]["fine"][60:] - b[k]["fine"][60:]) ** 2)
                                   + np.mean((a[k]["coarse"] - b[k]["coarse"]) ** 2)) / 2) for k in a]))


def prominence(raw, hz):
    i = int(round(hz))
    if i < 25 or i > len(raw) - 25:
        return 0.
    return float(raw[i - 1:i + 2].max() - np.median(raw[i - 20:i + 21]))


def best_speed(raw, sheet_rpm, count):
    """Shaft speed within 7% below and 2% above the sheet whose blade harmonics stand out most."""
    grid = sheet_rpm * np.arange(.93, 1.0201, .001)
    scores = [sum(w * max(0, prominence(raw, k * count * rpm / 60)) for k, w in enumerate(WEIGHTS, 1)) for rpm in grid]
    top = np.flatnonzero(np.array(scores) >= max(scores) - .3)
    return float(grid[top].mean()), float(max(scores))


def estimate(theory, spec, p, seen, twin):
    """Values for one theory, from the fit clips only."""
    kind, _, what = theory.partition(" ")
    new, sheet = deepcopy(p), nominal(spec)
    ids = [c["id"] for c in spec["components"] if c["type"] == kind]
    if theory == "room noise":
        new["room"] += float(np.median([seen[k]["coarse"][-2:].mean() - twin[k]["coarse"][-2:].mean() for k in seen]))
        return new, f"Room noise {p['room']:.0f} → {new['room']:.0f} dB"
    if what == "loudness":
        for k in ids:
            new["level"][k] += float(np.median(seen[k]["fine"][200:1100] - twin[k]["fine"][200:1100]))
        return new, f"{kind.title()} loudness " + ", ".join(f"{new['level'][k]:+.1f}" for k in ids) + " dB"
    options = [p["count"][kind]] if what == "speed" else [n for n in USUAL[kind] if n != p["count"][kind]]
    fits = {n: [best_speed(seen[k]["raw"], sheet["rpm"][k], n) for k in ids] for n in options}
    n = max(fits, key=lambda n: sum(score for _, score in fits[n]))
    for k, (rpm, _) in zip(ids, fits[n]):
        new["rpm"][k] = round(rpm, 1)
    speeds = ", ".join(f"{new['rpm'][k]:.0f}" for k in ids)
    if what == "speed":
        return new, f"{kind.title()} speeds {speeds} rpm"
    old, new["count"][kind] = p["count"][kind], n
    return new, f"{COUNT[kind].title()} per {kind} {old} → {n}, speeds {speeds} rpm"


def clues(spec, p, seen, twin):
    """Numerical evidence for the planner. It never contains the hidden values or the validation clips."""
    rows = []
    for c in spec["components"]:
        k, raw = c["id"], seen[c["id"]]["raw"]
        line = p["count"][c["type"]] * p["rpm"][k] / 60
        rows.append(dict(machine=k, expected_line_hz=round(line, 1), line_height_db=round(prominence(raw, line), 1),
                         loudness_error_db=round(float(np.median(seen[k]["fine"][200:1100] - twin[k]["fine"][200:1100])), 1),
                         high_band_error_db=round(float((seen[k]["coarse"][-2:] - twin[k]["coarse"][-2:]).mean()), 1)))
    return rows


def run(layout, note, provider, emit, seed, truth=None, start=None):
    """emit(dict) is called after every round. Returns the final record. start continues from an earlier twin."""
    spec = site.design(layout)
    truth, p = truth or hidden(spec, seed), deepcopy(start) if start else nominal(spec)
    heard = [spectra(record(spec, truth, seed + i)) for i in (1, 2, 3)]  # fit, validation, test
    fit, valid = heard[:2]
    floor = distance(fit, valid)
    target = floor * MARGIN
    render = lambda q, i: spectra(record(spec, q, seed + 100 + i))
    twin = render(p, 0)
    error = first = distance(render(p, 1), valid)
    shown = max(fit, key=lambda k: np.mean(np.abs(fit[k]["fine"][60:] - twin[k]["fine"][60:])))
    curve = lambda s: [round(float(v), 1) for v in s[shown]["fine"][60:700:3]]
    kinds = sorted({c["type"] for c in spec["components"]})
    theories = [f"{k} {what}" for k in kinds for what in ("speed", "blade count", "loudness")] + ["room noise"]
    emit(dict(round=0, theory="spec sheet", change="First twin, straight from the spec sheet", reason="", source="",
              error=round(error, 2), kept=True, twin=curve(twin)),
         dict(floor=round(floor, 2), target=round(target, 2), machine=shown, site=curve(fit), hz=[60, 3]))
    history, failed = [], set()
    for number in range(1, MAX_ROUNDS + 1):
        open_theories = [t for t in theories if t not in failed]
        if error <= target or not open_theories:
            break
        trials = {t: estimate(t, spec, p, fit, twin) for t in open_theories}
        default = min(trials, key=lambda t: distance(render(trials[t][0], 2), fit))
        pick, source = planner.propose(provider,
            "A digital twin of a machine room must sound like the real room. Choose the one theory that best explains the "
            "remaining mismatch. A low line height means the expected blade line is absent at that frequency, so the speed "
            "or blade count on the sheet is wrong. Do not repeat a rejected theory. Copy theory exactly from the options. "
            "Give the physical reason in under 120 characters.",
            dict(options=open_theories, evidence=clues(spec, p, fit, twin), history=history, error_db=round(error, 2),
                 target_db=round(target, 2)),
            dict(theory=default, reason="Largest drop in mismatch on the fit clips."))
        theory = pick["theory"] if pick["theory"] in trials else default
        if theory != pick["theory"]:
            source, pick = "local", dict(reason="Largest drop in mismatch on the fit clips.")
        new, change = trials[theory]
        score = distance(render(new, 10 + number), valid)
        kept = score <= error * (1 - MIN_GAIN)
        if kept:
            p, error, failed = new, score, set()
            twin = render(p, 20 + number)
        else:
            failed.add(theory)
        history.append(dict(theory=theory, kept=kept, error_db=round(score, 2)))
        emit(dict(round=number, theory=theory, change=change, reason=pick["reason"][:160], source=source,
                  error=round(score, 2), kept=kept, twin=curve(twin)))
    final = distance(render(p, 50), heard[2])
    fitted = layout.model_copy(update=dict(groups=[
        site.Group(type=c["type"], count=1, rpm=round(p["rpm"][c["id"]])) for c in spec["components"]]))
    table = [dict(machine=c["label"], sheet=round(c["params"]["rpm"]), fitted=round(p["rpm"][c["id"]]),
                  actual=round(truth["rpm"][c["id"]]), parts=COUNT[c["type"]], sheet_count=nominal(spec)["count"][c["type"]],
                  fitted_count=p["count"][c["type"]], actual_count=truth["count"][c["type"]]) for c in spec["components"]]
    return dict(confident=final <= floor * 1.25, first=round(first, 2), error=round(final, 2), floor=round(floor, 2),
                limit=round(floor * 1.25, 2), params=p, table=table, layout=fitted.model_dump(), spec=site.design(fitted))
