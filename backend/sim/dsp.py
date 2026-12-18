"""Stateful signal generators whose phases, filters and pending events continue across blocks."""
from functools import lru_cache
from zlib import crc32

import numpy as np
from scipy.signal import butter, lfilter, sosfilt, tf2sos

TAU = 2 * np.pi
CONTROL_HZ = 200.0


@lru_cache(maxsize=512)
def design(sr: int, kind: str, *args) -> np.ndarray:
    """SOS filter scaled to unit impulse-response energy.

    White noise of unit variance therefore comes out at unit RMS, and a unit
    impulse comes out with unit energy.
    """
    def lim(f):
        return float(np.clip(f, 5.0, 0.46 * sr))

    def band(lo, hi):
        hi = lim(hi)
        return butter(2, [min(lim(lo), 0.8 * hi), hi], "bandpass", fs=sr, output="sos")

    if kind == "band":
        sos = band(*args)
    elif kind == "pink":  # -3 dB/octave, band-limited
        pink = tf2sos([0.049922035, -0.095993537, 0.050612699, -0.004408786],
                      [1, -2.494956002, 2.017265875, -0.522189400])
        sos = np.vstack([pink, band(*args)])
    elif kind == "ring":  # exponentially decaying sine: frequency, decay time
        w, r = TAU * lim(args[0]) / sr, np.exp(-1.0 / (args[1] * sr))
        sos = np.array([[0, np.sin(w), 0, 1, -2 * r * np.cos(w), r * r]])
    else:
        raise ValueError(kind)
    impulse = np.zeros(2 * sr)
    impulse[0] = 1.0
    sos = sos.copy()
    sos[0, :3] /= np.sqrt(np.sum(sosfilt(sos, impulse) ** 2))
    return sos


class Voice:
    """Generator toolbox for one sound source.

    Each named stream has its own RNG, keyed by (seed, call, source, name), so
    adding a fault never changes the noise of the healthy part of the signal.
    """

    def __init__(self, sr: int, seed: int, name: str):
        self.sr, self.seed, self.name = sr, seed & (2**64 - 1), name
        self.n, self.call, self.state = 0, 0, {}

    def begin(self, n: int, call: int) -> None:
        self.n, self.call = n, call

    def reset(self) -> None:
        """Forget filter memory and pending events, keep rotation phases."""
        self.state = {k: v for k, v in self.state.items() if k[0] == "phase"}

    def rng(self, name: str, call: int | None = None) -> np.random.Generator:
        key = crc32(f"{self.name}/{name}".encode())
        return np.random.default_rng([self.seed, self.call if call is None else call, key])

    def drift(self, name: str, sigma: float = 1.0, tau: float = 0.4) -> np.ndarray:
        """Slow random process (Ornstein-Uhlenbeck) with standard deviation sigma."""
        m = int(np.ceil(self.n / self.sr * CONTROL_HZ)) + 1
        a = np.exp(-(self.n / self.sr) / (m - 1) / tau)
        rng = self.rng("drift:" + name)
        last = self.state.get(("drift", name))
        if last is None:
            last = rng.standard_normal()
        steps = np.sqrt(1 - a * a) * rng.standard_normal(m - 1)
        pts = np.concatenate([[last], lfilter([1.0], [1.0, -a], steps, zi=[a * last])[0]])
        self.state["drift", name] = pts[-1]
        return sigma * np.interp(np.arange(1, self.n + 1) * (m - 1) / self.n, np.arange(m), pts)

    def phase(self, name: str, hz, jitter: float = 0.003) -> np.ndarray:
        """Running phase in cycles; element 0 is the last value of the previous block."""
        start = self.state.get(("phase", name))
        if start is None:
            start = self.rng("phase:" + name, 0).random()
        inc = hz * (1 + self.drift("phase:" + name, jitter)) / self.sr
        out = np.concatenate([[start], start + np.cumsum(inc)])
        self.state["phase", name] = out[-1]
        return out

    def tone(self, name: str, cycles: np.ndarray) -> np.ndarray:
        """Unit-RMS tone with slight amplitude and phase noise."""
        if (cycles[-1] - cycles[0]) / self.n > 0.46:  # would alias
            return np.zeros(self.n)
        offset = TAU * self.rng("offset:" + name, 0).random()
        arg = TAU * cycles[1:] + offset + self.drift("pm:" + name, 0.12, 0.3)
        return np.sqrt(2) * (1 + self.drift("am:" + name, 0.07, 0.2)) * np.sin(arg)

    def filt(self, name: str, x: np.ndarray, *spec) -> np.ndarray:
        sos = design(self.sr, *spec)
        zi = self.state.get(("filter", name))
        if zi is None:
            zi = np.zeros((len(sos), 2))
        y, self.state["filter", name] = sosfilt(sos, x, zi=zi)
        return y

    def noise(self, name: str, *spec) -> np.ndarray:
        """Unit-RMS filtered noise."""
        rng = self.rng("noise:" + name)
        if ("filter", name) not in self.state:  # skip the filter's start-up transient
            self.filt(name, rng.standard_normal(self.sr // 4), *spec)
        return self.filt(name, rng.standard_normal(self.n), *spec)

    def _place(self, name: str, times: np.ndarray, amps: np.ndarray) -> np.ndarray:
        """Impulses at fractional sample times; those past the block end are carried over."""
        old_t, old_a = self.state.get(("events", name), (np.empty(0), np.empty(0)))
        t, a = np.concatenate([old_t, times]), np.concatenate([old_a, amps])
        later = t >= self.n
        carry_t, carry_a = t[later] - self.n, a[later]
        t, a = t[~later], a[~later]
        i = t.astype(int)
        frac = t - i
        x = np.zeros(self.n + 1)
        np.add.at(x, i, a * (1 - frac))
        np.add.at(x, i + 1, a * frac)
        if x[-1]:
            carry_t, carry_a = np.append(carry_t, 0.0), np.append(carry_a, x[-1])
        self.state["events", name] = carry_t, carry_a
        return x[:-1]

    def periodic(self, name: str, cycles: np.ndarray, rate: float, jitter: float = 0.01) -> np.ndarray:
        """One impulse per cycle, randomly jittered (fraction of a period). Unit power at `rate`."""
        rng = self.rng("events:" + name)
        k = np.arange(np.floor(cycles[0]) + 1, np.floor(cycles[-1]) + 1)
        t = np.interp(k, cycles, np.arange(-1, self.n))
        period = self.n / (cycles[-1] - cycles[0])
        # The constant +3 sigma keeps jittered events causal.
        t = np.maximum(t + period * jitter * (3 + np.clip(rng.standard_normal(len(k)), -3, 3)), 0)
        amps = (1 + 0.2 * rng.standard_normal(len(k))) / np.sqrt(1.04)
        return self._place(name, t, amps * np.sqrt(self.sr / rate))

    def bursts(self, name: str, rate: float, nominal: float, size: int = 1, spread: float = 0.0) -> np.ndarray:
        """Poisson bursts of ~`size` random impulses within ~`spread` s. Unit power at `nominal` bursts/s."""
        rng = self.rng("events:" + name)
        starts = rng.random(rng.poisson(rate * self.n / self.sr)) * self.n
        counts = 1 + rng.poisson(size - 1, len(starts))
        t = np.repeat(starts, counts)
        t = t + rng.random(len(t)) * spread * self.sr
        amps = rng.choice([-1.0, 1.0], len(t)) * rng.lognormal(0, 0.5, len(t)) / np.exp(0.25)
        return self._place(name, t, amps * np.sqrt(self.sr / (nominal * size)))
