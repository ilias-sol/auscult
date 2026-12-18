"""Reproducible measurements and decision rules. No provider, simulator or labels."""
from hashlib import sha256
import json

import numpy as np
from scipy import signal

from . import dsp

VERSION = "1.1"


def digest(value):
    return sha256(json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def manifest(audio):
    return {k: dsp.audio_sha256(x) for k, x in audio.items()}


def features(x, sr, mode):
    """One feature vector per second, on raw PCM, at a common sample rate."""
    frames = x[:len(x)//sr*sr].reshape(-1, sr).astype(float)
    if mode == "envelope":
        y = signal.sosfilt(signal.butter(4, [1600, 7000], fs=sr, output="sos", btype="bandpass"), frames)
        frames = abs(signal.hilbert(y, axis=1))
        frames -= frames.mean(axis=1, keepdims=True)
    _, p = signal.welch(frames, fs=sr, nperseg=4096, axis=1)
    if mode == "envelope":
        p = p[:, 1:257]
    else:
        p = p[:, 1:2049]
    return dsp.db(p.reshape(len(p), -1, 4).sum(axis=-1))


def distance(bank, x, k=3):
    normal = bank.reshape(-1,bank.shape[-1])
    center = np.median(normal,axis=0)
    scale = 1+np.median(abs(normal-center),axis=0)
    z = abs(x-center)/scale
    return np.partition(z, -k, axis=1)[:,-k:].mean(axis=1)


def band_view(x, band):
    lo,hi = band
    return x[...,round(lo/15.625):round(hi/15.625)]


def field_fit(bank,band,k):
    b = band_view(bank,band)
    validation = np.stack([distance(np.delete(b, i, 0), b[i],k) for i in range(len(b))])
    limit = max(.5,float(np.percentile(validation,90)))
    fp = float(np.mean((validation>limit).mean(axis=1)>=.6))
    return b, limit, fp


MEL_LO, MEL_HI, MELS = 40, 7900, 96


def unsteadiness(x, sr):
    """How far each of 96 mel bands jumps above its own median: 95th minus 50th percentile, in dB."""
    f, _, z = signal.stft(x.astype(float), sr, nperseg=1024, noverlap=512, boundary=None)
    mel = lambda q: 2595*np.log10(1+q/700)
    e = 700*(10**(np.linspace(mel(MEL_LO), mel(MEL_HI), MELS+2)/2595)-1)
    bank = np.maximum(0, np.minimum((f-e[:-2, None])/(e[1:-1]-e[:-2])[:, None], (e[2:, None]-f)/(e[2:]-e[1:-1])[:, None]))
    s = 10*np.log10(bank @ (abs(z)**2) + 1e-12)
    return np.percentile(s, 95, axis=1)-np.percentile(s, 50, axis=1)


def halves(x, sr):
    """Two four-second halves of the eight seconds after the two-second survey."""
    return np.stack([unsteadiness(x[(2+4*i)*sr:(6+4*i)*sr], sr) for i in (0, 1)])


def whitened(bank, x, ridge=.1):
    """Regularized Mahalanobis distance from the reference halves, per band."""
    spread = bank.std(axis=0)+.3
    z, d = (bank-bank.mean(axis=0))/spread, (x-bank.mean(axis=0))/spread
    _, s, v = np.linalg.svd(z, full_matrices=False)
    c = v @ d
    return float((np.sum(c**2/(s**2/len(bank)+ridge))+(d @ d-c @ c)/ridge)/len(d))


def steady(audio, plan):
    """Reference halves set the limit with their own clip left out. Both fresh halves must agree."""
    sr = plan["sr"]
    bank = np.stack([halves(v, sr) for name, v in audio.items() if name.startswith("ref")])
    flat = lambda b: b.reshape(-1, b.shape[-1])
    held = np.array([[whitened(flat(np.delete(bank, i, 0)), h) for h in clip] for i, clip in enumerate(bank)])
    limit = float(np.percentile(held, 90))
    fp = float(np.mean((held > limit).all(axis=1)))
    values = [whitened(flat(bank), h) for h in halves(audio["sample"], sr)]
    hits = sum(v > limit for v in values)
    outcome = "supported" if hits == 2 else "nominal" if hits == 0 else "inconclusive"
    if min(np.std(v) for v in audio.values()) < 1e-5:
        outcome = "inconclusive"
    return dict(status=outcome, subject="Persistent deviation" if outcome == "supported" else
                "Within reference range" if outcome == "nominal" else "Insufficient evidence",
                detail=f"{hits} of 2 fresh halves are less steady than the {limit:.1f} reference limit allows. "
                       "A single channel cannot localize a component.",
                metric="Unsteadiness score", threshold=round(limit, 3), reference_alert_rate=round(fp, 4),
                chart=[round(v, 3) for v in values], columns=["Time", "Score", "Alarm"],
                rows=[[f"{2+4*i}–{6+4*i} s", round(v, 2), "Yes" if v > limit else "No"] for i, v in enumerate(values)],
                prediction="Both four-second halves after the survey exceed the limit set by the machine's own recordings.")


def field(audio, plan):
    if plan["method"] == "unsteadiness":
        return steady(audio, plan)
    mode, sr = plan["method"], plan["sr"]
    features_ref = np.stack([features(v,sr,mode) for name,v in audio.items() if name.startswith("ref")])
    k,band = plan["top"],plan["band"]
    bank,limit,fp = field_fit(features_ref,band,k)
    x = band_view(features(audio["sample"],sr,mode)[2:],band)
    values = distance(bank,x,k)
    first, rest = np.split(values, [len(values)//2])
    hits = [int((v > limit).sum()) for v in (first, rest)]
    consistent = all(n >= .6*len(v) for n, v in zip(hits, (first, rest)))
    quiet = int(sum(hits)) <= .2*len(values)
    outcome = "supported" if consistent else "nominal" if quiet else "inconclusive"
    if fp>.15 or min(np.std(v) for v in audio.values()) < 1e-5:
        outcome = "inconclusive"
    return dict(status=outcome, subject="Persistent deviation" if outcome=="supported" else
                "Within reference range" if outcome=="nominal" else "Insufficient evidence",
                detail=f"{sum(hits)} of {len(values)} fresh windows exceed the {limit:.2f} reference limit. "
                       "A single channel cannot localize a component.",
                metric="Robust deviation score", threshold=round(limit,3), reference_alert_rate=round(fp,4),
                rows=[[f"{i+2}–{i+3} s",round(float(v),3),"above" if v>limit else "within"]
                      for i,v in enumerate(values)], columns=["Window","Score","Limit"],
                chart=[round(float(v),3) for v in values], hits=hits,
                prediction="At least 60% of windows in each half exceed the 90th percentile of held-out normal distances.")


BEARINGS={"fan":(3.57,3500),"pump":(3.05,2800),"gearbox":(4.1,4500)}


def rack_score(x, sr, rpm, kind):
    order,center=BEARINGS[kind]
    return dsp.envelope_peak_db(x,sr,.8*center,1.25*center,rpm/60*order)


def survey_rack(audio, spec):
    ranking = []
    for c in spec["components"]:
        if c["type"] not in BEARINGS:
            continue
        mics=sorted(spec["mics"],key=lambda m:np.linalg.norm(np.subtract(m["position"],c["position"])))
        for mic in mics[:2]:
            values = [[rack_score(audio[f"{p}_{i}_{mic['id']}"], spec["sample_rate"], c["params"]["rpm"],c["type"])
                       for i in range(3)] for p in ("ref","survey")]
            score = float(np.median(values[1])-np.median(values[0]))
            ranking.append(dict(id=c["id"],kind=c["type"],mic=mic["id"],rpm=c["params"]["rpm"],gain=round(score,2)))
    return sorted(ranking, key=lambda a: -a["gain"])


def rack(audio, plan):
    def measure(prefix):
        return np.array([rack_score(audio[f"{prefix}_{i}_{plan['mic']}"],plan["sr"],plan["rpm"],plan["kind"])
                         for i in range(3)])
    ref, on, off, ctrl = map(measure, ("ref", "on", "off", "control"))
    effect, other = on-off, on-ctrl
    passed = ((on-np.median(ref) >= 5) & (effect >= 5) & (abs(other) <= 3))
    ok = passed.sum() >= 2 and np.median(effect) >= 5 and plan["gain"] >= 4
    freq = plan["rpm"]/60*BEARINGS[plan["kind"]][0]
    label=plan["kind"].title()+" "+plan["id"][len(plan["kind"]):]
    return dict(status="supported" if ok else "inconclusive", id=plan["id"] if ok else None,
                subject=f"{label} · bearing signature" if ok else "No repeatable attribution",
                detail=f"Median drop at {freq:.1f} Hz modulation was {np.median(effect):.1f} dB. "
                       f"Control changed by {np.median(abs(other)):.1f} dB. {passed.sum()}/3 pairs passed.",
                metric="Envelope prominence · dB",columns=["Pair","Running","Suspect off","Control off"],
                rows=[[str(i+1),*[round(float(x[i]),2) for x in (on,off,ctrl)]] for i in range(3)],
                prediction=f"At {freq:.1f} Hz, expect ≥5 dB excess and ≥5 dB drop with {plan['id']} off, "
                           f"≤3 dB change with {plan['control']} off, in at least two of three fresh trials.")


def rail_model(audio, plan, split):
    rows = [r for r in plan["meta"] if r["split"] in ("fit", "valid", split)]
    x = np.array([[1,r["speed"],r["temp"],r["rain"],*[r["section"]==s for s in ("S2","S3","S4")]] for r in rows],float)
    y = np.array([dsp.band_energy_db(audio[r["key"]],plan["sr"],*plan["band"]) for r in rows])
    fit, val = [np.array([r["split"]==tag for r in rows]) for tag in ("fit","valid")]
    coeff = np.linalg.lstsq(x[fit],y[fit],rcond=None)[0]
    simple, reg = y-y[fit].mean(), y-x@coeff
    errors = [round(float(np.mean(abs(a[val]))),3) for a in (simple,reg)]
    used = errors[1]<errors[0] and plan["method"]=="regression"
    residual = reg if used else simple
    matrix = residual[[r["split"]==split for r in rows]].reshape(4,4)
    return matrix, dict(errors=errors,used=used,coeff=coeff.round(4).tolist())


def rail_candidates(grid):
    items = []
    for tag, matrix in (("T",grid),("S",grid.T)):
        for i, row in enumerate(matrix):
            items.append(dict(id=tag+str(i+1),gain=round(float(np.median(row)),2),
                              repeats=int((row>=5).sum())))
    return sorted(items,key=lambda item:-item["gain"])


def railway(audio, plan):
    a, info = rail_model(audio, plan, "survey")
    b, _ = rail_model(audio, plan, "confirm")
    target = plan["id"]
    def check(grid):
        x = grid if target.startswith("T") else grid.T
        idx = int(target[1])-1
        return bool((x[idx]>=5).sum()>=3 and (np.delete(x,idx,0)>=5).sum()<=1)
    ok = check(a) and check(b)
    clean = np.max(a)<5 and np.max(b)<5
    status = "supported" if ok else "nominal" if clean else "inconclusive"
    kind = "Train" if target.startswith("T") else "Section"
    return dict(status=status,id=target if ok else None,
                subject=f"{kind} {target} · persistent change" if ok else
                "Within reference range" if clean else "No repeatable attribution",
                detail=f"Held-out error fell from {info['errors'][0]:.2f} to {info['errors'][1]:.2f} dB. "
                + ("The change repeats across independent passes." if ok else "No group passed both tests.")
                if info["used"] else "Used the constant reference. Context correction was not applied.",
                model=info, metric="Residual energy · dB", columns=["Train","S1","S2","S3","S4"],
                rows=[[f"T{i+1}",*row] for i,row in enumerate(b.round(2).tolist())],
                survey=a.round(2).tolist(),
                prediction=f"{target} must exceed the reference by ≥5 dB in 3/4 crossings on both passes, "
                           "with at most one excess elsewhere per pass.")


def verify(audio, plan):
    return {"field":field, "rack":rack, "rail":railway}[plan["family"]](audio,plan)
