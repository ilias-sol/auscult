"""Honest repeated benchmark of Auscult's local planner.

Usage: python -m backend.evaluate [--quick] [--repeats N] [--seed S]
                                  [--holdout DIR] [--output FILE]

Each case runs agent.judge with the local planner. Randomness is seeded by
patching backend.agent.secrets.randbits, and sockets are blocked, so nothing
touches the network. Faults are the positives; clean, transient and normal
cases are negatives. Inconclusive verdicts are never counted as correct.
An optional holdout folder (<asset>/test/{normal|anomaly}_id_00_000000NN.wav,
NN = 20..27, assets fan and pump) is read through a patched agent.sample.
The bundled reference bank is not modified.
"""
import argparse
import random
import sys
from collections import Counter
from pathlib import Path
from unittest import mock

from . import agent, app, site

FAULTS = {"bearing", "track", "wheel", "anomaly"}
HEAD = ["Condition", "Runs", "Faults", "Supported true", "False positives", "Missed anomalies",
        "Correct normal", "Inconclusive", "Wrong component", "Precision", "Abstention", "Sensitivity"]
LAYOUT = site.Layout(name="Evaluation plant", mics=2, groups=[
    site.Group(type="pump", count=4, rpm=1450), site.Group(type="fan", count=2, rpm=0)])


def synthetic_cases(quick, seed):
    """Build (asset, label, config) triples, each with and without rain."""
    cases = []
    for rain in (False, True):
        weather = "rain" if rain else "dry"

        def add(asset, case, label, **kw):
            cfg = app.Experiment(asset=asset, case=case, rain=rain, provider="local", **kw)
            cases.append((asset, f"{label} · {weather}", cfg))
        for t in range(1, 7):
            add("rack", "bearing", f"bearing {t}", target=t)
        for c in ("transient", "clean"):
            add("rack", c, c)
        for c in ("track", "wheel", "transient", "clean"):
            add("rail", c, c)
        add("plant", "bearing", "bearing 3 (4 identical pumps)", target=3, layout=LAYOUT)
        for c in ("transient", "clean"):
            add("plant", c, c, layout=LAYOUT)
    if quick:
        keep = sorted(random.Random(seed).sample(range(len(cases)), len(cases) // 2))
        cases = [cases[i] for i in keep]
    return cases


def holdout_cases():
    """One config per real file; model_construct skips the 0..3 index limit."""
    return [(f"{a} (holdout)", c, app.Experiment.model_construct(
                asset=a, case=c, index=i, provider="local"))
            for a in ("fan", "pump") for c in ("normal", "anomaly") for i in range(20, 28)]


def classify(fault, truth, verdict):
    status = verdict.get("status")
    if status == "supported":
        if not fault:
            return "fp"
        return "wc" if truth.get("id") and verdict.get("id") != truth["id"] else "tp"
    if status == "nominal":
        return "miss" if fault else "cn"
    return "inc"


def run(cfg, tag, rep, seed, failures):
    rng = random.Random(f"{seed}|{tag}|{rep}")
    fault = cfg.case in FAULTS
    quiet = lambda *a: None
    with mock.patch("backend.agent.secrets.randbits", side_effect=lambda k: rng.getrandbits(k)):
        try:
            _, _, verdict, truth, _ = agent.judge(cfg, quiet, quiet)
            return classify(fault, truth, verdict), fault
        except Exception:
            failures.append(tag)
            return "inc", fault


def fmt(n, d):
    return f"{n / d:.2f} ({n}/{d})" if d else "n/a"


def row(label, rs):
    c = Counter(o for o, _ in rs)
    faults = sum(f for _, f in rs)
    return [label, len(rs), faults, c["tp"], c["fp"], c["miss"], c["cn"], c["inc"], c["wc"],
            fmt(c["tp"], c["tp"] + c["fp"] + c["wc"]), fmt(c["inc"], len(rs)), fmt(c["tp"], faults)]


def render(results, args, failures):
    out = ["# Auscult benchmark evaluation", "",
           f"Planner: local only, no network. Seed {args.seed}, {args.repeats} repeat(s) per synthetic case"
           + (", quick mode (half of the synthetic cases)." if args.quick else "."),
           "Each holdout file is run once because the field path is deterministic.", "",
           "- **Supported true**: fault correctly flagged, with the right component where one exists.",
           "- **False positives**: a clean, transient or normal case flagged as a fault.",
           "- **Missed anomalies**: a real fault judged nominal.",
           "- **Wrong component**: fault flagged but blamed on another component.",
           "- **Inconclusive**: no decision; never counted as correct.",
           "- **Precision** = supported true / all supported verdicts. **Abstention** = inconclusive / runs.",
           "- **Sensitivity** = supported true / all faults, so abstentions and misses both count against it.", ""]
    for asset in dict.fromkeys(a for a, _ in results):
        groups = {l: rs for (a, l), rs in results.items() if a == asset}
        out += [f"## {asset}", "", "| " + " | ".join(HEAD) + " |", "|" + "---|" * len(HEAD)]
        rows = [row(l, rs) for l, rs in groups.items()] + [row("**All**", sum(groups.values(), []))]
        out += ["| " + " | ".join(map(str, r)) + " |" for r in rows]
        errors = [(sum(1 for o, _ in rs if o in ("fp", "miss", "wc")), l) for l, rs in groups.items()]
        bad = ", ".join(f"{l} ({n})" for n, l in sorted(errors, reverse=True) if n)
        out += ["", f"Error attribution (false positives, misses, wrong component): {bad or 'none'}.", ""]
    out.append(f"Runs that raised an error and were counted as inconclusive: {len(failures)}.")
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser(prog="python -m backend.evaluate", description=__doc__.split("\n")[0])
    p.add_argument("--output", help="write the Markdown report to this file instead of stdout")
    p.add_argument("--quick", action="store_true", help="evaluate half of the synthetic cases")
    p.add_argument("--holdout", help="folder with extra anonymized WAV files for fan and pump")
    p.add_argument("--repeats", type=int, default=3, help="seeded repeats per synthetic case")
    p.add_argument("--seed", type=int, default=0, help="base seed for reproducible runs")
    args = p.parse_args()
    root = Path(args.holdout) if args.holdout else None
    if root:
        missing = sum(not (root / a / "test" / f"{c}_id_00_{i:08}.wav").is_file()
                      for a in ("fan", "pump") for c in ("normal", "anomaly") for i in range(20, 28))
        if missing:
            sys.exit(f"Holdout folder is incomplete: {missing} expected file(s) missing.")
    results, failures = {}, []
    with mock.patch("socket.socket", side_effect=OSError("network disabled")):
        for asset, label, cfg in synthetic_cases(args.quick, args.seed):
            for rep in range(args.repeats):
                results.setdefault((asset, label), []).append(run(cfg, f"{asset}|{label}", rep, args.seed, failures))
        if root:
            load = lambda asset, case, index: agent.read_wav(root / asset / "test" / f"{case}_id_00_{index:08}.wav")
            with mock.patch.object(agent, "sample", load):
                for asset, label, cfg in holdout_cases():
                    results.setdefault((asset, label), []).append(
                        run(cfg, f"{asset}|{label}|{cfg.index}", 0, args.seed, failures))
    report = render(results, args, failures)
    if args.output:
        Path(args.output).write_text(report, encoding="utf-8")
    else:
        sys.stdout.write(report)


if __name__ == "__main__":
    main()
