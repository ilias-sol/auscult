"""Synthetic rail observations. Only the experiment operator knows the injection."""
import numpy as np
from scipy.signal import butter, sosfilt

SR = 16000
TRAINS = [f"T{i+1}" for i in range(4)]
SECTIONS = [f"S{i+1}" for i in range(4)]


def generate(seed, case, rain):
    rng = np.random.default_rng(seed)
    target = int(rng.integers(4))
    location = rng.normal(0, 1.5, 4)
    t = np.arange(SR) / SR
    band = butter(3, [300, 6100], btype="bandpass", fs=SR, output="sos")
    out = {}
    meta = []
    for split in ("fit", "fit", "valid", "survey", "confirm"):
        for i, train in enumerate(TRAINS):
            for j, section in enumerate(SECTIONS):
                speed = int(rng.integers(50, 121))
                temp = int(rng.integers(2, 31))
                wet = int(rng.random() < (.85 if rain and split in ("survey", "confirm") else .35))
                gain = .008 * 10**((.09*(speed-85) - .07*(temp-15) + 5*wet
                                    + location[j] + rng.normal(0, .45)) / 20)
                x = sosfilt(band, rng.normal(size=SR))
                x += .4*np.sin(2*np.pi*(180+speed*2)*t) + .3*np.sin(2*np.pi*87*t)
                if split in ("survey", "confirm"):
                    hits = []
                    if case == "wheel" and i == target:
                        hits = np.arange(.04, .98, np.pi*.91*3.6/speed)
                    elif case == "track" and j == target:
                        delay = 2.5*3.6/speed
                        hits = [.1, .1+delay, .65, .65+delay]
                    elif case == "transient" and split == "survey" and i == j == target:
                        hits = [.23, .29, .45, .55]
                    for hit in hits:
                        a = int(hit*SR)
                        u = t[:min(1200, SR-a)]
                        x[a:a+len(u)] += 8*np.exp(-u/.022)*np.sin(2*np.pi*3240*u)
                key = f"pass{len(out):03}"
                out[key] = np.tanh(gain*x).astype("float32")
                meta.append(dict(key=key, train=train, section=section, speed=speed,
                                 temp=temp, rain=wet, split=split))
    identity = TRAINS[target] if case == "wheel" else SECTIONS[target] if case == "track" else None
    return out, meta, dict(kind=case, id=identity)
