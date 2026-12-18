"""Speed challenge: if a motor causes a line, the line must move when that motor's speed does.

The checker sees a locked plan and PCM. This module never imports the simulator or
the agent; measure() only receives an opaque capture callback.
Replay an export with: python -m backend.challenge <file.zip>
"""
import io
import json
import sys
import zipfile

import numpy as np
from scipy import signal

from . import dsp, verify

VERSION = "speed-1.0"
MULTIPLIERS = (.8, .9, 1.15)
RPM_LIMITS = (300, 4800)
PAIRS = 3
MAX_TRIALS = 6
CONDITIONS = ("base", "shift", "control")
RULE = dict(pairs=PAIRS, required=2, present_db=10, rise_db=5, fall_db=5, control_db=3,
            tolerance_hz=3, separation_hz=8)
RULE_TEXT = ("In at least two of three fresh pairs: the original line is ≥10 dB above its local floor; the predicted "
             "line rises ≥5 dB; the original line falls ≥5 dB; the strongest line in the scanned range is within 3 Hz "
             "of the prediction; and the original line changes ≤3 dB when only the control motor changes speed.")
ASSUMPTIONS = [
    "All audio is simulated. No physical motor is controlled.",
    "The simulator applies the commanded speed. There is no independent tachometer.",
    "The bearing order (impacts per shaft turn) is known and does not change with speed.",
    "Each pair reuses one new noise seed, so only the commanded speed differs. Real recordings would vary more.",
    "A line that follows speed links it to this motor. It does not prove which part is worn.",
    "SHA-256 locks reveal changes to this record. They are not a signature or a trusted timestamp.",
]


def percent(m):
    return f"{round(m*100)}%"


def component(plan, name):
    return next(c for c in plan["spec"]["components"] if c["id"] == name)


def line_hz(rpm, kind, multiplier=1):
    return rpm/60*verify.BEARINGS[kind][0]*multiplier


def scan_range(f0, f1):
    """Wide enough to search blindly, narrow enough to exclude second harmonics."""
    return [round(.65*min(f0, f1), 2), round(1.35*max(f0, f1), 2)]


def unavailable(plan, verdict):
    if plan.get("family") != "rack":
        return "The speed challenge needs a simulated rack or site."
    if verdict["status"] != "supported":
        return "The original test did not support an attribution, so there is nothing to challenge."
    return None


def hypotheses(name, f0, f1):
    return dict(motor=f"{name} is the source. The line moves from {f0:.1f} to {f1:.1f} Hz.",
                fixed=f"A fixed background source. The line stays at {f0:.1f} Hz and nothing new appears at {f1:.1f} Hz.")


def options(plan):
    # Group probes can settle on a peer of the surveyed candidate. Use the named machine's own speed.
    suspect, control = component(plan, plan["id"]), component(plan, plan["control"])
    rpm = suspect["params"]["rpm"]
    out = []
    for m in MULTIPLIERS:
        f0, f1 = line_hz(rpm, suspect["type"]), line_hz(rpm, suspect["type"], m)
        reason = None
        if not all(RPM_LIMITS[0] <= c["params"]["rpm"]*m <= RPM_LIMITS[1] for c in (suspect, control)):
            reason = "Outside the simulated 300–4800 rpm range"
        elif abs(f1-f0) < RULE["separation_hz"]:
            reason = f"Shift of {abs(f1-f0):.1f} Hz is too small to resolve"
        out.append(dict(multiplier=m, rpm=round(rpm*m), original_hz=round(f0, 2), predicted_hz=round(f1, 2),
                        scan=scan_range(f0, f1), hypotheses=hypotheses(plan["id"], f0, f1),
                        available=reason is None, reason=reason))
    return out


def prepare(plan, parent, multiplier, trial):
    """Build the complete prediction. The caller publishes its digest before any capture."""
    option = next((o for o in options(plan) if o["multiplier"] == multiplier), None)
    if option is None or not option["available"]:
        raise ValueError(option["reason"] if option else "Choose one of the offered speeds")
    if not 0 <= trial < MAX_TRIALS:
        raise ValueError("No challenge attempts left for this run")
    suspect, control = component(plan, plan["id"]), component(plan, plan["control"])
    return dict(version=VERSION, experiment="speed", parent=parent, trial=trial, sr=plan["sr"],
                id=suspect["id"], kind=suspect["type"], rpm=suspect["params"]["rpm"], mic=plan["mic"],
                control=control["id"], control_rpm=control["params"]["rpm"], multiplier=multiplier,
                new_rpm=option["rpm"], original_hz=option["original_hz"], predicted_hz=option["predicted_hz"],
                scan=option["scan"], hypotheses=option["hypotheses"], rule=dict(RULE), rule_text=RULE_TEXT,
                assumptions=list(ASSUMPTIONS))


def measure(plan, commitment, capture):
    """Record fresh pairs. Only the judged microphone is kept."""
    if verify.digest(plan) != commitment:
        raise ValueError("Plan changed after it was locked")
    m, audio = plan["multiplier"], {}
    for i in range(PAIRS):
        index = 100+10*plan["trial"]+i  # Original survey, probes and confirmation all use indices below 100.
        for name, speed in (("base", None), ("shift", {plan["id"]: m}), ("control", {plan["control"]: m})):
            audio[f"{name}_{i}"] = capture(index, True, None, speed)[plan["mic"]]
    return audio


def envelope(x, sr, kind):
    """Power spectrum of the bearing-band envelope, with the same recipe as dsp.envelope_peak_db."""
    center = verify.BEARINGS[kind][1]
    env = np.abs(signal.hilbert(dsp._bandpass(x, sr, .8*center, 1.25*center)))
    env = env-env.mean()
    q = max(1, int(sr//2000))
    env = signal.decimate(env, q, ftype="fir") if q > 1 else env
    return np.fft.rfftfreq(len(env), q/sr), np.abs(np.fft.rfft(env*np.hanning(len(env))))**2


def prominence(f, p, hz):
    near = abs(f-hz) <= max(RULE["tolerance_hz"], 1.5*(f[1]-f[0]))
    hood = (f >= .6*hz) & (f <= 1.4*hz) & ~near
    if not near.any() or hood.sum() < 3:
        return 0.0
    return float(dsp.db(p[near].max())-dsp.db(np.median(p[hood])))


def check(audio, plan):
    """Pure decision from PCM and the locked plan. Frequencies are derived again here."""
    f0, f1 = line_hz(plan["rpm"], plan["kind"]), line_hz(plan["rpm"], plan["kind"], plan["multiplier"])
    lo, hi = scan_range(f0, f1)
    tol = RULE["tolerance_hz"]
    curves, peaks = {c: [] for c in CONDITIONS}, {c: [] for c in CONDITIONS}
    rows, tests, fixed = [], [], []
    for i in range(PAIRS):
        old, new = {}, {}
        for c in CONDITIONS:
            f, p = envelope(audio[f"{c}_{i}"], plan["sr"], plan["kind"])
            view = (f >= lo) & (f <= hi)
            hz, power = f[view], p[view]
            curves[c].append(dsp.db(power)-dsp.db(np.median(power)))
            peaks[c].append(float(hz[power.argmax()]))
            old[c], new[c] = prominence(f, p, f0), prominence(f, p, f1)
        rise, fall, drift = new["shift"]-new["base"], old["base"]-old["shift"], old["control"]-old["base"]
        test = dict(present=old["base"] >= RULE["present_db"], rise=rise >= RULE["rise_db"],
                    fall=fall >= RULE["fall_db"], located=abs(peaks["shift"][i]-f1) <= tol,
                    control=abs(drift) <= RULE["control_db"])
        tests.append(test)
        fixed.append(test["present"] and test["control"] and not test["rise"]
                     and abs(fall) <= RULE["control_db"] and abs(peaks["shift"][i]-f0) <= tol)
        rows.append([str(i+1), round(rise, 2), round(-fall, 2), round(drift, 2),
                     "pass" if all(test.values()) else "fail"])
    need = RULE["required"]
    passed, stayed = sum(all(t.values()) for t in tests), sum(map(bool, fixed))
    usable = abs(f1-f0) >= RULE["separation_hz"] and min(np.std(x) for x in audio.values()) >= 1e-5
    status = "inconclusive" if not usable else "supported" if passed >= need else \
        "refuted" if stayed >= need else "inconclusive"
    mid = {c: round(float(np.median(peaks[c])), 2) for c in CONDITIONS}
    rise, fall, drift = (float(np.median([r[k] for r in rows])) for k in (1, 2, 3))
    if status == "supported":
        subject = "The line followed the motor"
        detail = (f"At {percent(plan['multiplier'])} speed the strongest line was at {mid['shift']:.1f} Hz, against a prediction "
                  f"of {f1:.1f} Hz. The original line changed by {fall:+.1f} dB. Changing {plan['control']} instead "
                  f"changed it by {drift:+.1f} dB. {passed}/{PAIRS} pairs passed.")
    elif status == "refuted":
        subject = "Prediction falsified: the line stayed fixed"
        detail = (f"The strongest line remained at {mid['shift']:.1f} Hz after {plan['id']} changed speed. "
                  f"{stayed}/{PAIRS} pairs match a fixed source. This contradicts the original attribution.")
    else:
        subject = "Inconclusive: neither explanation passed"
        labels = dict(present="the original line was too weak", rise="no clear line appeared at the prediction",
                      fall="the original line did not clearly fall", located="the strongest line was elsewhere",
                      control="the control also changed the original line")
        weak = [text for key, text in labels.items() if sum(t[key] for t in tests) < need]
        detail = ("The audio is silent or the shift is too small to measure." if not usable else
                  "In two or more pairs, "+"; ".join(weak)+"." if weak else
                  "Each condition passed in some pairs, but too few pairs passed them all.")
        detail += f" {passed}/{PAIRS} pairs passed."
    return dict(status=status, subject=subject, detail=detail, original_hz=round(f0, 2), predicted_hz=round(f1, 2),
                measured_hz=mid, resolution_hz=round(float(f[1]-f[0]), 3), passed=passed, fixed=stayed,
                columns=["Pair", "New line", "Old line", "Control", "Result"], rows=rows,
                spectrum=dict(hz=[round(float(v), 2) for v in hz],
                              **{c: [round(float(v), 2) for v in np.median(curves[c], axis=0)] for c in CONDITIONS}))


def create(plan, commitment, audio, locked_at, recorded_at, prior=()):
    return dict(version=VERSION, plan=plan, commitment=commitment, locked_at=locked_at, recorded_at=recorded_at,
                recordings=verify.manifest(audio), verdict=check(audio, plan), prior=list(prior))


def replay(cert, audio):
    if cert["version"] != VERSION or cert["plan"]["version"] != VERSION:
        return {"ok": False, "error": "Checker version differs"}
    if verify.digest(cert["plan"]) != cert["commitment"]:
        return {"ok": False, "error": "Plan changed"}
    if verify.manifest(audio) != cert["recordings"]:
        return {"ok": False, "error": "PCM changed"}
    verdict = check(audio, cert["plan"])
    return {"ok": verify.digest(verdict) == verify.digest(cert["verdict"]), "count": len(audio), "verdict": verdict}


def bundle(cert, audio):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("challenge.json", json.dumps(cert, indent=2, ensure_ascii=False))
        for name, x in audio.items():
            archive.writestr(f"audio/{name}.f32", x.astype("<f4").tobytes())
    return buf.getvalue()


def read_bundle(path):
    with zipfile.ZipFile(path) as archive:
        cert = json.loads(archive.read("challenge.json"))
        audio = {k: np.frombuffer(archive.read(f"audio/{k}.f32"), "<f4") for k in cert["recordings"]}
    return cert, audio


if __name__ == "__main__":
    result = replay(*read_bundle(sys.argv[1]))
    if "verdict" in result:
        result["verdict"].pop("spectrum")
    print(json.dumps(result, indent=2, ensure_ascii=True))
    sys.exit(0 if result["ok"] else 1)
