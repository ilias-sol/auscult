"""Record one real investigation for the autonomous demo (web/demo/).

Start the app, then: python tools/record_demo.py [--provider grok] [--port 8000]
Every API answer and audio clip is stored as returned. Nothing is edited afterwards.
"""
import argparse
from datetime import date
import json
from pathlib import Path
import time

import httpx

OUT = Path(__file__).resolve().parents[1] / "web" / "demo"
BRIEF = "12 × 8 m. 4 pumps at 1500 rpm, 2 fans at 2800 rpm. 3 microphones. Waterworks hall. Heavy rain."


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--provider", default="grok", choices=["grok", "local"])
    args.add_argument("--port", type=int, default=8000)
    args.add_argument("--target", type=int, default=3, help="machine that gets the hidden fault")
    args = args.parse_args()
    http = httpx.Client(base_url=f"http://127.0.0.1:{args.port}/api/", timeout=120)
    calls, files = {}, {}

    def ask(url, data=None):
        reply = http.get(url) if data is None else http.post(url, json=data)
        reply.raise_for_status()
        return reply.json()

    def keep(url, data=None):
        calls[url] = ask(url, data)
        return calls[url]

    site = keep("setup", dict(asset="plant", note=BRIEF, provider=args.provider))
    twin = "refine/" + keep("refine", dict(asset="plant", note=BRIEF, provider=args.provider, layout=site["layout"]))["id"]
    while (fit := ask(twin))["status"] == "running":
        time.sleep(.5)
    if fit["status"] != "done":
        raise SystemExit(f"Not recorded. {fit}")
    calls[twin] = fit
    layout = fit["result"]["layout"]
    run = ask("runs", dict(asset="plant", note=BRIEF, provider=args.provider, case="bearing",
                           target=args.target, rain=site["rain"], layout=layout))["id"]
    path = f"runs/{run}"
    while (state := ask(path))["status"] == "running":
        time.sleep(.3)
    if state["status"] != "done" or state["verdict"]["status"] != "supported":
        raise SystemExit(f"Not recorded. Run ended as {state.get('verdict', state)}")
    calls[path] = state
    keep(path + "/reveal")
    speed = path + "/challenge"
    options = keep(speed)
    choice = next(o["multiplier"] for o in options["options"] if o["available"])
    lock = keep(speed + "/lock", dict(multiplier=choice))
    keep(speed + "/measure", dict(commitment=lock["commitment"]))
    for base in (path, speed + "/1"):
        for tamper in ("false", "true"):
            keep(f"{base}/replay?tamper={tamper}", {})
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.wav"):
        old.unlink()
    sounds = [f"{path}/clip/{name}" for name in state["clips"]]
    sounds += [f"{speed}/1/clip/{name}_0" for name in ("base", "shift", "control")]
    for i, url in enumerate(sounds):
        files[url] = f"clip{i}.wav"
        (OUT / files[url]).write_bytes(http.get(url).raise_for_status().content)
    planners = sorted({e["source"] for e in state["events"] if e["source"]} | {site["source"]} | {r["source"] for r in fit["rounds"] if r["source"]})
    record = dict(recorded=date.today().isoformat(), run=run, brief=BRIEF, planners=planners, twin=twin, calls=calls, files=files)
    (OUT / "run.json").write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    print("Twin:", [(r["theory"], r["source"], r["error"], r["kept"]) for r in fit["rounds"]],
          {k: fit["result"][k] for k in ("confident", "first", "error", "floor")})
    print("Recorded", state["verdict"]["subject"], "· site:", site["source"], "· planners:", planners,
          "· events:", len(state["events"]), "· seconds:", state["events"][-1]["elapsed"])


if __name__ == "__main__":
    main()
