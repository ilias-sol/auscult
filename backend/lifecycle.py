"""Keep listening after commissioning: follow normal drift, but never learn a fault as normal.

python -m backend.lifecycle [--provider local|grok] writes web/demo/lifecycle.json and lifecycle.svg.
Each week the agent records through the microphones it placed and checks two things:
  1. Bearing line. 5 dB above its commissioning level for two weeks opens a case, which starts an
     investigation by itself. The twin is frozen until the case is closed.
  2. Mismatch with the twin. Above the limit for two weeks, with no bearing alarm, the twin is refined again from its
     current state with new clips beside each machine. The new version is adopted only if it meets the confidence limit.
The site, its drift, the wear and the repair are simulated and follow the fixed STORY below. The agent never reads it.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path

import numpy as np

from . import agent, refine, site, verify

OUT = Path(__file__).resolve().parents[1] / "web" / "demo"
WEEKS, SEED = 26, 4100
STORY = dict(drift=7, wear=14, repair=21, machine="pump3")
LAYOUT = site.Layout(groups=[dict(type="pump", count=4, rpm=1500), dict(type="fan", count=2, rpm=2800)], mics=3)


def condition(truth, week):
    """The hidden state of the site in a given week."""
    now, faults = deepcopy(truth), {}
    if week >= STORY["drift"]:  # pumps carry more load, and the room gets louder
        for key in now["rpm"]:
            if key.startswith("pump"):
                now["rpm"][key] *= .985
                now["level"][key] += 3
        now["room"] += 4
    if STORY["wear"] <= week < STORY["repair"]:
        faults[STORY["machine"]] = min(.95, .2 + .15 * (week - STORY["wear"]))
    return now, faults


def bearing(spec, audio, p):
    """Bearing line of each machine at its nearest placed microphone."""
    near = {c["id"]: min(spec["mics"], key=lambda m: np.linalg.norm(np.subtract(m["position"], c["position"])))["id"]
            for c in spec["components"]}
    return {c["id"]: verify.rack_score(audio[near[c["id"]]], refine.SR, p["rpm"][c["id"]], c["type"]) for c in spec["components"]}


def investigate(layout, machine, provider):
    """The ordinary locked investigation. Only the simulator is told which machine is worn."""
    from .app import Experiment
    number = [c["id"] for c in site.design(site.Layout(**layout))["components"]].index(machine)+1
    locked = []
    cfg = Experiment(asset="plant", case="bearing", target=number, layout=layout, provider=provider)
    plan, audio, verdict, *_ = agent.judge(cfg, lambda *a: None, lambda plan, text: locked.append(verify.digest(plan)))
    return dict(status=verdict["status"], id=verdict["id"], detail=verdict["detail"], plan_sha256=locked[0])


def run(provider="local", seed=SEED, weeks=WEEKS):
    spec, truth = site.design(LAYOUT), refine.hidden(site.design(LAYOUT), seed)
    first = refine.run(LAYOUT, "", provider, lambda *a: None, seed, truth=truth)
    hear = lambda p, s, faults=None: refine.record(spec, p, s, faults, placed=True)
    sound = lambda p, s: refine.spectra(hear(p, s))
    reach = lambda p, s: round(refine.distance(sound(p, s), sound(p, s + 1)) * 1.25, 2)
    twin, layout, version = first["params"], first["layout"], 1
    limit = start = reach(twin, seed + 400)
    healthy = [bearing(spec, hear(truth, seed + 500 + i), twin) for i in range(3)]
    base = {k: sorted(h[k] for h in healthy)[1] for k in healthy[0]}
    log = [dict(week=0, kind="commission", text=f"Twin 1 adopted at {first['error']:.2f} dB, limit {first['limit']:.2f} dB")]
    rows, case, drifting, rising = [], None, 0, 0
    for week in range(1, weeks + 1):
        now, faults = condition(truth, week)
        audio = hear(now, seed + 1000 + week, faults)
        error = refine.distance(sound(twin, seed + 2000 + week), refine.spectra(audio))
        rise = {k: v - base[k] for k, v in bearing(spec, audio, twin).items()}
        worst = max(rise, key=rise.get)
        rows.append(dict(week=week, error=round(error, 2), rise={k: round(v, 1) for k, v in rise.items()}, twin=version))
        rising = rising + 1 if rise[worst] >= 5 else 0
        if case:
            if rise[case] < 5:
                log.append(dict(week=week, kind="close", text="Bearing line back to its commissioning level. Case closed, learning resumes"))
                case, drifting = None, 0
            continue
        if rising >= 2:
            case = worst
            log.append(dict(week=week, kind="case", text=f"Bearing line up {rise[case]:.0f} dB, loudest for {case}. Similar pumps overlap, so this is only a hint. Twin frozen"))
            found = investigate(layout, STORY["machine"], provider)
            log.append(dict(week=week, kind="verdict", text=f"Investigation ran by itself. {(found['id'] or 'no machine').capitalize()} {found['status']}, plan {found['plan_sha256'][:8]}", **found))
            continue
        drifting = drifting + 1 if error > limit and not rising else 0
        if drifting >= 2:
            again = refine.run(LAYOUT, "", provider, lambda *a: None, seed + 3000 + week, truth=now, start=twin)
            if again["confident"]:
                twin, layout, version, drifting = again["params"], again["layout"], version + 1, 0
                limit = reach(twin, seed + 450 + week)
                log.append(dict(week=week, kind="update", text=f"Drift explained. Twin {version} adopted at {again['error']:.2f} dB"))
            else:
                log.append(dict(week=week, kind="hold", text=f"Drift not explained at {again['error']:.2f} dB. Twin {version} kept, person asked"))
    return dict(provider=provider, seed=seed, story=STORY, limit=start, mics=len(spec["mics"]), weeks=rows, log=log)


def draw(r):
    W, L, R, weeks = 880, 60, 30, len(r["weeks"])
    x = lambda w: L + (W - L - R) * (w - .5) / weeks
    text = lambda a, b, s, more="": f'<text x="{a:.0f}" y="{b:.0f}" {more}>{s}</text>'
    name = lambda s: s.replace("pump", "Pump ").replace("Pump3", "Pump 3")
    out = [text(30, 38, "After commissioning, the agent keeps listening", 'font-size="22" font-weight="600"'),
           text(30, 60, "One recording per week through the three placed microphones. Simulated site.", 'font-size="14" fill="#525957"')]

    def panel(top, height, high, title, limit, note, series):
        y = lambda v: top + height * (1 - max(0, min(high, v)) / high)
        out.append(text(30, top - 34, title, 'font-weight="600" stroke="#f8f8f5" stroke-width="6" paint-order="stroke"'))
        for v in range(0, high + 1, high // 4 or 1):
            out.append(f'<line x1="{L}" x2="{W-R}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="#cfd1cb"/>' + text(L - 10, y(v) + 4, v, 'text-anchor="end" font-size="13" fill="#525957"'))
        out.append(f'<line x1="{L}" x2="{W-R}" y1="{y(limit):.1f}" y2="{y(limit):.1f}" stroke="#525957" stroke-width="1.5" stroke-dasharray="6 4"/>' + text(W - R, y(limit) - 6, note, 'text-anchor="end" font-size="13" fill="#525957"'))
        for values, color, width in series:
            path = "".join(f'{"L" if i else "M"}{x(i+1):.1f} {y(v):.1f}' for i, v in enumerate(values))
            out.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{width}" stroke-linejoin="round"/>')

    for e in r["log"]:
        if e["week"]:
            out.append(f'<line x1="{x(e["week"]):.1f}" x2="{x(e["week"]):.1f}" y1="124" y2="436" stroke="#1a201f" stroke-dasharray="2 4"/>')
    panel(130, 124, 4, "Mismatch between twin and site, dB", r["limit"], f"limit {r['limit']:.2f}", [([w["error"] for w in r["weeks"]], "#146954", 2.5)])
    loudest = [max(w["rise"].values()) for w in r["weeks"]]
    panel(312, 124, 28, "Loudest bearing line above its commissioning level, dB", 5, "case opens at 5", [(loudest, "#eb4c16", 2.5)])
    for w in range(2, weeks + 1, 2):
        out.append(text(x(w), 456, w, 'text-anchor="middle" font-size="13" fill="#525957"'))
    out.append(text(30, 456, "week", 'font-size="13" fill="#525957"'))
    y = 492
    for i, e in enumerate([e for e in r["log"] if e["week"] and e["kind"] != "verdict"], 1):
        out.append(f'<circle cx="{x(e["week"]):.1f}" cy="113" r="11" fill="#1a201f"/>'
                   + text(x(e["week"]), 118, i, 'text-anchor="middle" font-size="13" font-weight="600" fill="#fff"')
                   + f'<circle cx="41" cy="{y-5}" r="11" fill="#1a201f"/>' + text(41, y, i, 'text-anchor="middle" font-size="13" font-weight="600" fill="#fff"')
                   + text(62, y, f'Week {e["week"]}. {name(e["text"])}'))
        if e["kind"] == "case":
            y += 24
            out.append(text(62, y, name(next(v["text"] for v in r["log"] if v["kind"] == "verdict")), 'font-weight="600"'))
        y += 30
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {y}" role="img" font-family="Inter,Segoe UI,Arial,sans-serif" font-size="15" fill="#1a201f"><title>Twenty-six weeks of monitoring</title>'
            f'<rect x=".5" y=".5" width="{W-1}" height="{y-1}" rx="8" fill="#f8f8f5" stroke="#cfd1cb"/>' + "".join(out) + "</svg>\n")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--provider", default="local", choices=["local", "grok"])
    result = run(args.parse_args().provider)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "lifecycle.json").write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
    (OUT / "lifecycle.svg").write_text(draw(result), encoding="utf-8", newline="\n")
    for entry in result["log"]:
        print(entry["week"], entry["kind"], entry["text"])
    print("weekly error", [w["error"] for w in result["weeks"]])
