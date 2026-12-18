"""Sound models. Healthy signals have ~unit RMS at nominal speed/load.

Fault levels are dB relative to the healthy component at severity 0.5.
"""
import numpy as np

from .dsp import Voice


def rotation_hz(kind: str, p: dict) -> float:
    if kind == "wheel":
        return p["speed_kmh"] / 3.6 / (np.pi * p["diameter_m"])
    return p["rpm"] / 60


def _gain(severity: float, db: float) -> float:
    return severity / 0.5 * 10 ** (db / 20)


def _bearing(v: Voice, shaft, f0, order, resonance):
    hits = v.periodic("bearing", order * shaft, order * f0)
    ring = v.filt("bearing_ring", hits, "ring", resonance, 0.0012)
    return 0.95 * ring + 0.3 * v.noise("bearing_hiss", "band", 2500, 9000)


def _harmonics(v: Voice, name, cycles, amps):
    return sum(a * v.tone(f"{name}{k}", k * cycles) for k, a in enumerate(amps, 1))


def _shaft_modulation(shaft, depth):
    return 1 + depth * np.sin(2 * np.pi * shaft[1:])


def fan(v, p, s, load, faults):
    f0 = rotation_hz("fan", p)
    shaft = v.phase("shaft", f0 * s)
    blades = _harmonics(v, "blade", p["blades"] * shaft, (0.6, 0.3, 0.17, 0.08))
    if "imbalance" in faults:
        blades = blades * _shaft_modulation(shaft, 0.6 * faults["imbalance"])
    y = s**2 * (blades + 0.04 * v.tone("shaft", shaft) + 0.72 * v.noise("air", "pink", 60, 4000))
    if sev := faults.get("bearing_wear"):
        y += s * _gain(sev, -11) * _bearing(v, shaft, f0, 3.57, 3500)
    if sev := faults.get("imbalance"):
        y += s**2 * _gain(sev, -13) * v.tone("imbalance", shaft)
    if sev := faults.get("blade_damage"):
        tick = v.filt("tick_ring", v.periodic("tick", shaft, f0, 0.003), "ring", 1900, 0.0006)
        y += s**2 * _gain(sev, -13) * (
            0.85 * tick + 0.42 * v.tone("damage1", shaft) + 0.3 * v.tone("damage2", 2 * shaft))
    if sev := faults.get("loose_mount"):
        hits = v.bursts("rattle", 3 * s, 3, size=8, spread=0.09)
        y += s * _gain(sev, -14) * (0.6 * v.filt("rattle_a", hits, "ring", 950, 0.002)
                                    + 0.8 * v.filt("rattle_b", hits, "band", 1500, 9000))
    return y


def pump(v, p, s, load, faults):
    f0 = rotation_hz("pump", p)
    shaft = v.phase("shaft", f0 * s)
    mains = v.phase("mains", 2 * p["mains_hz"], 0.0002)
    vanes = _harmonics(v, "vane", p["vanes"] * shaft, (0.6, 0.3, 0.12))
    if "impeller_damage" in faults:
        vanes = vanes * _shaft_modulation(shaft, 0.6 * faults["impeller_damage"])
    y = s**2 * (vanes + 0.05 * v.tone("shaft", shaft) + 0.64 * v.noise("flow", "pink", 80, 2500))
    y += _harmonics(v, "hum", mains, (0.3, 0.15, 0.08))
    if sev := faults.get("cavitation"):
        hits = v.bursts("bubbles", 40 * s**2, 40, size=4, spread=0.012)
        y += _gain(sev, -13) * v.filt("crackle", hits, "band", 2500, 11000)
    if sev := faults.get("bearing_wear"):
        y += s * _gain(sev, -14) * _bearing(v, shaft, f0, 3.05, 2800)
    if sev := faults.get("impeller_damage"):
        y += s**2 * _gain(sev, -13) * v.tone("impeller", shaft)
    return y


def psu(v, p, s, load, faults):
    mains = v.phase("mains", 2 * p["mains_hz"], 0.0002)
    amps = np.array([0.7, 0.35, 0.2, 0.1])
    if sev := faults.get("capacitor_aging"):
        amps[:3] += _gain(sev, -12) * np.array([0.3, 0.45, 0.84])
    y = (0.4 + load) * _harmonics(v, "hum", mains, amps) + 0.57 * v.noise("cooling", "pink", 100, 3000)
    if sev := faults.get("coil_whine"):
        whine = v.phase("whine", 9300 + 2500 * load, 0.002)
        ripple = 1 + 0.25 * np.sin(2 * np.pi * mains[1:])
        y += (0.4 + load) * _gain(sev, -16) * ripple * v.tone("whine", whine)
    if sev := faults.get("arcing"):
        hits = v.bursts("arc", 10 * (0.4 + load), 10, size=3, spread=0.004)
        y += _gain(sev, -14) * v.filt("arc_snap", hits, "band", 2000, 13000)
    return y


def pipe(v, p, s, load, faults):
    flow = p["flow"] * s
    y = flow**2 * (1 + v.drift("surge", 0.08, 0.5)) * v.noise("turbulence", "band", 50, 800)
    if sev := faults.get("leak"):
        y += flow * _gain(sev, -16) * v.noise("leak", "band", 2000, 7000)
    if sev := faults.get("water_hammer"):
        hits = v.periodic("hammer", v.phase("hammer", 0.7 * flow, 0.02), 0.7, 0.02)
        y += flow * _gain(sev, -12) * (0.85 * v.filt("thump_a", hits, "ring", 48, 0.06)
                                       + 0.5 * v.filt("thump_b", hits, "ring", 115, 0.03))
    return y


def gearbox(v, p, s, load, faults):
    f0 = rotation_hz("gearbox", p)
    shaft = v.phase("shaft", f0 * s)
    y = _harmonics(v, "mesh", p["teeth"] * shaft, (0.65, 0.35, 0.18))
    y += 0.06 * v.tone("shaft", shaft) + 0.65 * v.noise("casing", "pink", 100, 3000)
    y *= s**2
    if sev := faults.get("tooth_wear"):
        for k, a in ((1, 0.56), (2, 0.36), (3, 0.23)):
            for side in (-k, k):
                y += s**2 * _gain(sev, -12) * a * v.tone(f"side{side}", (p["teeth"] + side) * shaft)
    if sev := faults.get("bearing_wear"):
        y += s * _gain(sev, -14) * _bearing(v, shaft, f0, 4.1, 4500)
    return y


def wheel(v, p, s, load, faults):
    f0 = rotation_hz("wheel", p)
    shaft = v.phase("shaft", f0 * s)
    y = s**2 * (0.99 * (1 + v.drift("roughness", 0.06, 0.3)) * v.noise("rolling", "band", 200, 2000)
                + 0.05 * v.tone("shaft", shaft))
    if p["rail_joint_m"] > 0:
        rate = p["speed_kmh"] / 3.6 / p["rail_joint_m"]
        hits = v.periodic("joint", v.phase("joint", rate * s), rate)
        y += s * 0.3 * v.filt("joint_ring", hits, "ring", 400, 0.005)
    if sev := faults.get("flat_spot"):
        hits = v.periodic("flat", shaft, f0, 0.003)
        y += s * _gain(sev, -12) * (0.75 * v.filt("flat_a", hits, "ring", 260, 0.008)
                                    + 0.65 * v.filt("flat_b", hits, "ring", 2300, 0.0015))
    if sev := faults.get("bearing_wear"):
        y += s * _gain(sev, -11) * _bearing(v, shaft, f0, 7.2, 3000)
    return y


RENDER = {"fan": fan, "pump": pump, "psu": psu, "pipe": pipe, "gearbox": gearbox, "wheel": wheel}

# Source loudness at 1 m relative to a fan.
LEVEL_DB = {"fan": 0, "pump": 0, "psu": -5, "pipe": -6, "gearbox": -1, "wheel": 0}


def _rain(v):
    drops = v.bursts("drops", 45, 45)
    return 0.8 * v.noise("rain", "pink", 300, 12000) + 0.6 * v.filt("drop_ring", drops, "band", 1500, 8000)


def _hvac(v):
    blower = v.phase("blower", 118.0, 0.004)
    return (0.8 * v.noise("rumble", "band", 60, 250)
            + 0.55 * v.tone("blower", blower) + 0.2 * v.tone("blower2", 2 * blower))


def _speech(v):
    glottis = v.periodic("glottis", v.phase("pitch", 135.0, 0.08), 135.0, 0.005)
    breath = 0.35 * v.rng("breath").standard_normal(v.n)
    out = 0.0
    for i, (lo, hi, a) in enumerate(((350, 800, 0.8), (900, 1900, 0.5), (2200, 3000, 0.25))):
        vowel = np.exp(v.drift(f"vowel{i}", 0.6, 0.12))
        out = out + a * vowel * v.filt(f"formant{i}", glottis + breath, "band", lo, hi)
    syllables = np.clip(v.drift("syllable", 1.0, 0.07) + 0.2, 0, None)
    phrases = 1 / (1 + np.exp(-6 * (v.drift("phrase", 1.0, 0.8) + 0.5)))
    return out * syllables * phrases


def _traffic(v):
    swell = np.exp(v.drift("swell", 0.6, 1.5) - 0.36)
    return swell * (0.9 * v.noise("road", "band", 30, 180) + 0.3 * v.noise("tyres", "pink", 200, 1500))


# name -> (generator, level in dBFS)
EVENTS = {"rain": (_rain, -38), "hvac": (_hvac, -36), "speech": (_speech, -34), "traffic": (_traffic, -34)}


def room(v):
    return 0.95 * v.noise("pink", "pink", 20, 14000) + 0.3 * v.noise("room", "band", 40, 110)
