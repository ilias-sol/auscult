"""Environment: places sound sources in space and records them with virtual microphones."""
import copy

import numpy as np
from scipy.signal import lfilter

from .catalog import CATALOG
from .dsp import Voice
from .sources import EVENTS, LEVEL_DB, RENDER, room

SPEED_OF_SOUND = 343.0
TARGET_DB = -24.0  # mean mic level with everything running nominally


def _db(x: float) -> float:
    return 10 ** (x / 20)


class _Component:
    def __init__(self, spec: dict, sr: int, seed: int):
        kind = spec.get("type")
        if kind not in CATALOG:
            raise ValueError(f"unknown component type {kind!r}; available: {sorted(CATALOG)}")
        self.id, self.kind = spec["id"], kind
        self.params = {**CATALOG[kind]["params"], **(spec.get("params") or {})}
        self.position = np.array(spec.get("position", (0, 0, 0)), float)
        self.level = _db(LEVEL_DB[kind])
        self.state = {"on": True, "speed": 1.0, "load": float(self.params.get("load", 1.0))}
        self.faults: dict[str, float] = {}
        self.voice = Voice(sr, seed, "component:" + self.id)
        self.paths: list[tuple[float, int, float | None]] = []  # gain, delay, lowpass pole
        self.reset()

    def reset(self) -> None:
        self.voice.reset()
        self.tail = None
        self.lowpass: dict[int, np.ndarray] = {}


class Environment:
    def __init__(self, spec: dict, seed: int = 0):
        self._spec = copy.deepcopy(spec)
        self.seed = int(seed)
        self.sample_rate = sr = int(spec.get("sample_rate", 32000))
        self._mics = [(m["id"], np.array(m.get("position", (0, 0, 0)), float)) for m in spec["mics"]]
        components = [_Component(c, sr, self.seed) for c in spec["components"]]
        self._components = {c.id: c for c in components}
        if not self._mics:
            raise ValueError("spec needs at least one microphone")
        if len(self._components) != len(components) or len({m for m, _ in self._mics}) != len(self._mics):
            raise ValueError("component and mic ids must be unique")

        power = 0.0
        for c in components:
            for _, position in self._mics:
                dist = float(np.linalg.norm(c.position - position))
                gain = 1 / max(dist, 0.15)
                pole = float(np.exp(-2 * np.pi * min(24000 / dist, 0.45 * sr) / sr)) if dist > 2 else None
                c.paths.append((gain, round(dist / SPEED_OF_SOUND * sr), pole))
                power += (c.level * gain) ** 2 / len(self._mics)
        # Fixed preamp gain: switching components off really lowers the level.
        self._gain = _db(TARGET_DB) / np.sqrt(power) if power else 1.0

        self._ambient_gain = _db(float((spec.get("ambient") or {}).get("level_db", -50)))
        self._room = Voice(sr, self.seed, "ambient:room")
        self._events = {e: Voice(sr, self.seed, "ambient:" + e) for e in EVENTS}
        self._active_events: set[str] = set()
        self._call = 0
        self._random_faults = 0

    def _get(self, component_id: str) -> _Component:
        try:
            return self._components[component_id]
        except KeyError:
            raise ValueError(f"unknown component {component_id!r}; available: {list(self._components)}") from None

    def describe(self) -> dict:
        """Spec plus the current state of each component. Never reveals faults."""
        out = copy.deepcopy(self._spec)
        out["sample_rate"] = self.sample_rate
        for entry in out["components"]:
            c = self._components[entry["id"]]
            entry["params"] = dict(c.params)
            entry["controls"] = list(CATALOG[c.kind]["controls"])
            entry["state"] = dict(c.state)
        return out

    def record(self, seconds: float = 2.0) -> dict[str, np.ndarray]:
        n = round(seconds * self.sample_rate)
        if n < 1:
            raise ValueError("seconds must be positive")
        self._call += 1

        self._room.begin(n, self._call)
        ambient = self._ambient_gain * room(self._room)
        for name in sorted(self._active_events):
            generate, level = EVENTS[name]
            self._events[name].begin(n, self._call)
            ambient = ambient + _db(level) * generate(self._events[name])

        mix = [ambient.copy() for _ in self._mics]
        for c in self._components.values():
            if not c.state["on"]:
                continue
            c.voice.begin(n, self._call)
            y = RENDER[c.kind](c.voice, c.params, c.state["speed"], c.state["load"], c.faults)
            longest = max(delay for _, delay, _ in c.paths)
            if c.tail is None:
                c.tail = np.zeros(longest)
            line = np.concatenate([c.tail, self._gain * c.level * y])
            c.tail = line[len(line) - longest:]
            for i, (gain, delay, pole) in enumerate(c.paths):
                x = gain * line[longest - delay:longest - delay + n]
                if pole is not None:
                    x, c.lowpass[i] = lfilter([1 - pole], [1, -pole], x, zi=c.lowpass.get(i, np.zeros(1)))
                mix[i] += x
        return {mic: np.tanh(x).astype(np.float32) for (mic, _), x in zip(self._mics, mix)}

    def set_component(self, component_id: str, on: bool | None = None, speed: float | None = None,
                      load: float | None = None) -> dict:
        """Change controls and return the resulting state.

        Values are clamped to their range. A control the component type lacks
        (see CATALOG "controls") is ignored, which the returned state shows.
        """
        c = self._get(component_id)
        controls = CATALOG[c.kind]["controls"]
        for value in (speed, load):
            if value is not None and not np.isfinite(value):
                raise ValueError("speed and load must be finite numbers")
        if on is not None:
            if not on:
                c.reset()
            c.state["on"] = bool(on)
        if speed is not None and "speed" in controls:
            c.state["speed"] = float(np.clip(speed, 0.3, 1.5))
        if load is not None and "load" in controls:
            c.state["load"] = float(np.clip(load, 0.0, 1.0))
        return dict(c.state)

    def inject_fault(self, component_id: str, fault: str, severity: float = 0.5) -> None:
        c = self._get(component_id)
        available = CATALOG[c.kind]["faults"]
        if fault not in available:
            raise ValueError(f"unknown fault {fault!r} for {c.kind}; available: {list(available)}")
        if not np.isfinite(severity):
            raise ValueError("severity must be a finite number")
        c.faults[fault] = float(np.clip(severity, 0.0, 1.0))

    def inject_random_fault(self, rng_seed: int | None = None) -> None:
        """Without rng_seed the choice follows from the environment seed and how often this was called."""
        if rng_seed is None:
            self._random_faults += 1
            rng = np.random.default_rng([self.seed & (2**64 - 1), 0xFA17, self._random_faults])
        else:
            rng = np.random.default_rng(rng_seed)
        c = self._components[str(rng.choice(list(self._components)))]
        self.inject_fault(c.id, str(rng.choice(list(CATALOG[c.kind]["faults"]))), float(rng.uniform(0.4, 0.8)))

    def clear_faults(self) -> None:
        for c in self._components.values():
            c.faults.clear()

    def ground_truth(self) -> list[dict]:
        return [{"component_id": c.id, "fault": f, "severity": s}
                for c in self._components.values() for f, s in c.faults.items()]

    def set_ambient_event(self, event: str, on: bool) -> None:
        if event not in EVENTS:
            raise ValueError(f"unknown ambient event {event!r}; available: {list(EVENTS)}")
        if on:
            self._active_events.add(event)
        else:
            self._active_events.discard(event)

    def ambient_events(self) -> list[str]:
        """Currently active events."""
        return sorted(self._active_events)
