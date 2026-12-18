"""Deterministic signal processing. Everything the verifier trusts lives here."""
from __future__ import annotations

import hashlib

import numpy as np
from scipy import signal, stats

NPERSEG = 4096
UI_BINS = 256
UI_FMIN, UI_FMAX = 20.0, 16000.0


def audio_sha256(x: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(x, dtype=np.float32).tobytes()).hexdigest()


def psd(x: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray]:
    nper = min(NPERSEG, len(x))
    f, p = signal.welch(x.astype(np.float64), fs=sr, nperseg=nper, noverlap=nper // 2, window="hann")
    return f, p


def db(p: np.ndarray | float) -> np.ndarray | float:
    return 10.0 * np.log10(np.maximum(p, 1e-20))


def rms_db(x: np.ndarray, sr: int = 0) -> float:
    return float(db(np.mean(np.square(x.astype(np.float64)))))


def band_energy_db(x: np.ndarray, sr: int, lo: float, hi: float) -> float:
    f, p = psd(x, sr)
    m = (f >= lo) & (f < hi)
    if not m.any():
        return -200.0
    return float(db(np.sum(p[m]) * (f[1] - f[0])))


def tone_db(x: np.ndarray, sr: int, freq: float, tol_hz: float = 10.0) -> float:
    """Peak PSD level near `freq`, relative to the local noise floor (dB above median of +-15% neighbourhood)."""
    f, p = psd(x, sr)
    df = f[1] - f[0]
    tol = max(tol_hz, df)
    near = (f >= freq - tol) & (f <= freq + tol)
    hood = (f >= freq * 0.85) & (f <= freq * 1.15) & ~near
    if not near.any():
        return 0.0
    floor = np.median(p[hood]) if hood.sum() > 3 else np.median(p)
    return float(db(np.max(p[near])) - db(floor))


def _bandpass(x: np.ndarray, sr: int, lo: float, hi: float) -> np.ndarray:
    hi = min(hi, sr / 2 * 0.98)
    lo = max(lo, 1.0)
    sos = signal.butter(4, [lo, hi], btype="bandpass", fs=sr, output="sos")
    return signal.sosfiltfilt(sos, x.astype(np.float64))


def envelope_peak_db(x: np.ndarray, sr: int, lo: float, hi: float, mod_freq: float, tol_hz: float = 3.0) -> float:
    """Envelope (demodulation) spectrum: how strongly the energy in [lo,hi] is modulated at `mod_freq`.
    Classic bearing-fault detector. Returned as dB above the envelope spectrum's local median."""
    y = _bandpass(x, sr, lo, hi)
    env = np.abs(signal.hilbert(y))
    env = env - env.mean()
    # decimate envelope for resolution at low modulation frequencies
    q = max(1, int(sr // 2000))
    env = signal.decimate(env, q, ftype="fir") if q > 1 else env
    esr = sr / q
    n = len(env)
    spec = np.abs(np.fft.rfft(env * np.hanning(n))) ** 2
    f = np.fft.rfftfreq(n, 1 / esr)
    df = f[1] - f[0]
    tol = max(tol_hz, 1.5 * df)
    near = (f >= mod_freq - tol) & (f <= mod_freq + tol)
    hood = (f >= mod_freq * 0.6) & (f <= mod_freq * 1.4) & ~near
    if not near.any() or hood.sum() < 3:
        return 0.0
    return float(db(np.max(spec[near])) - db(np.median(spec[hood])))


def kurtosis(x: np.ndarray, sr: int, lo: float, hi: float) -> float:
    """Excess kurtosis of the band-passed signal: impulsiveness (bearing defects, cavitation, arcing, rattles)."""
    y = _bandpass(x, sr, lo, hi)
    return float(stats.kurtosis(y))


METRICS = {
    "rms_db": {"fn": rms_db, "params": [], "doc": "overall level in dBFS"},
    "band_energy_db": {"fn": band_energy_db, "params": ["lo", "hi"], "doc": "energy in band [lo,hi) Hz, dB"},
    "tone_db": {"fn": tone_db, "params": ["freq", "tol_hz"], "doc": "tonal peak near freq, dB above local floor"},
    "envelope_peak_db": {"fn": envelope_peak_db, "params": ["lo", "hi", "mod_freq", "tol_hz"],
                         "doc": "amplitude modulation of band [lo,hi] at mod_freq (envelope spectrum), dB above floor; bearing/impact detector"},
    "kurtosis": {"fn": kurtosis, "params": ["lo", "hi"], "doc": "excess kurtosis (impulsiveness) of band [lo,hi]"},
}


def compute_metric(name: str, x: np.ndarray, sr: int, params: dict) -> float:
    if name not in METRICS:
        raise ValueError(f"unknown metric {name!r}; available: {list(METRICS)}")
    spec = METRICS[name]
    kwargs = {k: float(params[k]) for k in spec["params"] if k in params}
    missing = [k for k in spec["params"] if k not in params and k != "tol_hz"]
    if missing:
        raise ValueError(f"metric {name} needs params {missing}")
    return float(spec["fn"](x, sr, **kwargs))


# ---------- UI / anomaly helpers ----------

_EDGES = np.geomspace(UI_FMIN, UI_FMAX, UI_BINS + 1)
UI_FREQS = np.sqrt(_EDGES[:-1] * _EDGES[1:])


def log_spectrum_db(x: np.ndarray, sr: int) -> np.ndarray:
    f, p = psd(x, sr)
    out = np.empty(UI_BINS)
    for i in range(UI_BINS):
        m = (f >= _EDGES[i]) & (f < _EDGES[i + 1])
        out[i] = np.mean(p[m]) if m.any() else np.interp(UI_FREQS[i], f, p)
    return db(out)


class Baseline:
    """Normal-state model per mic: mean/std of the log spectrum over 1 s frames, plus the raw audio frames."""

    def __init__(self) -> None:
        self.frames: dict[str, list[np.ndarray]] = {}
        self.sr = 0

    def add(self, mic: str, x: np.ndarray, sr: int) -> None:
        self.sr = sr
        self.frames.setdefault(mic, []).append(x.astype(np.float32))

    @property
    def ready(self) -> bool:
        return bool(self.frames) and all(len(v) >= 3 for v in self.frames.values())

    def stats(self, mic: str) -> tuple[np.ndarray, np.ndarray]:
        cache = getattr(self, "_stats", {})
        if mic not in cache:
            specs = np.array([log_spectrum_db(x, self.sr) for x in self.frames[mic]])
            cache[mic] = (specs.mean(0), specs.std(0))
            self._stats = cache
        return cache[mic]

    def metric_values(self, mic: str, name: str, params: dict) -> list[float]:
        return [compute_metric(name, x, self.sr, params) for x in self.frames[mic]]


def anomaly(spec_db: np.ndarray, base_mean: np.ndarray, base_std: np.ndarray) -> float:
    """0 = normal. ~0.5 = clear anomaly. Mean of the top-16 positive deviations in robust z units / 8."""
    z = (spec_db - base_mean) / (base_std + 1.5)
    top = np.sort(np.maximum(z, 0))[-16:]
    return float(np.mean(top) / 8.0)


def deviation_report(spec_db: np.ndarray, base_mean: np.ndarray, base_std: np.ndarray, n: int = 6) -> list[dict]:
    """Contiguous frequency regions where the current spectrum exceeds the baseline the most."""
    delta = spec_db - base_mean
    z = delta / (base_std + 1.5)
    hot = z > 1.5
    regions = []
    i = 0
    while i < UI_BINS:
        if hot[i]:
            j = i
            while j + 1 < UI_BINS and hot[j + 1]:
                j += 1
            k = i + int(np.argmax(delta[i:j + 1]))
            regions.append({"lo_hz": round(float(_EDGES[i]), 1), "hi_hz": round(float(_EDGES[j + 1]), 1),
                            "peak_hz": round(float(UI_FREQS[k]), 1), "max_excess_db": round(float(delta[k]), 1)})
            i = j + 1
        else:
            i += 1
    regions.sort(key=lambda r: -r["max_excess_db"])
    return regions[:n]


def top_peaks(x: np.ndarray, sr: int, n: int = 10) -> list[dict]:
    f, p = psd(x, sr)
    d = db(p)
    floor = signal.medfilt(d, 31)
    idx, props = signal.find_peaks(d - floor, prominence=6, distance=3)
    order = np.argsort(-props["prominences"])[:n]
    return [{"hz": round(float(f[idx[i]]), 1), "prominence_db": round(float(props["prominences"][i]), 1)} for i in order]
