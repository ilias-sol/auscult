"""Adaptive survey -> proposal -> preregistration -> fresh test -> independent check."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
import random
import secrets

import numpy as np
from scipy.io import wavfile

from . import planner, rail, verify, site
from .sim import Environment, SCENARIOS

ROOT = Path(__file__).resolve().parents[1]
ASSETS = {
    "pump": ("Centrifugal pump", "field", "MIMII · Pump 00"),
    "fan": ("Industrial fan", "field", "MIMII · Fan 00"),
    "plant": ("Generated site", "rack", "Custom geometry"),
    "rack": ("Server rack", "rack", "6 fans · 2 power supplies"),
    "rail": ("Rail network", "rail", "4 trains · 4 sections"),
    "custom": ("My equipment", "field", "User audio"),
}

CASES = {"pump":["anomaly","normal","blind"], "fan":["anomaly","normal","blind"],
         "rail":["track","wheel","transient","clean","blind"],
         "rack":["bearing","transient","clean","blind"], "custom":["recording"]}


CASES["plant"]=CASES["rack"]


def read_wav(path):
    sr,x=wavfile.read(path)
    if sr!=16000 or x.ndim!=1 or x.dtype!=np.int16:
        raise ValueError("Invalid reference bank")
    return x.astype("float32") / 32768


@lru_cache(maxsize=2)
def reference(asset):
    return {f"ref{i}": read_wav(path) for i,path in
            enumerate(sorted((ROOT/"recordings"/asset/"train").glob("*.wav")))}


def sample(asset, case, index):
    return read_wav(ROOT/"recordings"/asset/"test"/f"{case}_id_00_{index:08}.wav")


def rack_spec(cfg):
    spec=deepcopy(SCENARIOS["server_rack"]["spec"])
    spec["components"]=[c for c in spec["components"] if c["type"]!="fan" or int(c["id"][3:])<=cfg.fans]
    if cfg.rpm:
        for c in spec["components"]:
            if c["type"]=="fan":
                c["params"]["rpm"]=cfg.rpm
    return spec


def pick_control(spec, best, mic, healthy=()):
    """Predeclared control rule, fixed before any confirmation audio exists:
    exclude the candidate; prefer the same machine type, then peers the group
    probes already showed healthy (identical signature), then the machine
    acoustically farthest from the target mic; ties break on id."""
    mpos=next(m["position"] for m in spec["mics"] if m["id"]==mic)
    def key(c):
        d=float(np.linalg.norm(np.subtract(c["position"],mpos)))
        return (c["type"]!=best["kind"], c["id"] not in healthy, -round(d,2), c["id"])
    pool=[c for c in spec["components"] if c["id"]!=best["id"] and c["type"] in verify.BEARINGS]
    if not pool:
        pool=[c for c in spec["components"] if c["id"]!=best["id"]]
    chosen=min(pool,key=key)
    d=float(np.linalg.norm(np.subtract(chosen["position"],mpos)))
    why=("same type" if chosen["type"]==best["kind"] else "different type (no same-type peer)")
    if chosen["id"] in healthy:
        why+=", identical healthy peer"
    return chosen["id"], f"{why}, {d:.1f} m from {mic}"


def operator(cfg, seed, case):
    spec=site.design(cfg.layout) if cfg.asset=="plant" else rack_spec(cfg)
    machines=[c["id"] for c in spec["components"] if c["type"] in verify.BEARINGS]
    target=machines[cfg.target-1] if case=="bearing" and cfg.case!="blind" and 1<=cfg.target<=len(machines) else random.Random(seed).choice(machines)
    def capture(index, fault=True, off=None, speed=None):
        env=Environment(spec, seed=seed+index)
        if cfg.rain:
            env.set_ambient_event("rain",True)
        if fault and (case=="bearing" or (case=="transient" and index==4)):
            env.inject_fault(target,"bearing_wear",.95)
        if off:
            for part in (off if isinstance(off,list) else [off]):
                env.set_component(part,on=False)
        for part,multiplier in (speed or {}).items():
            if env.set_component(part,speed=multiplier)["speed"]!=multiplier:
                raise ValueError(f"{part} did not accept speed {multiplier}")
        return env.record(2)
    return spec,capture,dict(kind=case,id=target if case=="bearing" else None)


def judge(cfg, emit, lock, uploaded=None, keep=None):
    """keep privately receives the simulator's capture callback for later challenges."""
    seed=secrets.randbits(32)
    asset=cfg.asset
    family=ASSETS[asset][1]
    case=secrets.choice(CASES[asset][:-1]) if cfg.case=="blind" else cfg.case
    plan={"family":family, "asset":asset, "sr":32000 if family=="rack" else 16000,
          "version":verify.VERSION}
    emit("Survey", "Read the asset model", ASSETS[asset][0]+" · "+ASSETS[asset][2])
    if family=="field":
        if uploaded:
            audio,truth=uploaded,{"kind":"unlabelled","id":None}
        else:
            index=secrets.randbelow(4) if cfg.case=="blind" else cfg.index
            audio={**reference(asset),"sample":sample(asset,case,index)}
            truth={"kind":case,"id":None,"file":f"{asset}/test/{case}_id_00_{index:08}.wav"}
        emit("Fit", "Learn normal operation", f"{len(audio)-1} reference clips. Hold out each clip in turn to calibrate the alarm limit.")
        from .instruments import propose
        plan.update(propose(cfg,audio,emit))
        lock(plan, "Require ≥60% above the held-out limit in each half of the remaining audio.")
        playable={"Observed":"sample","Reference":"ref0"}
    elif family=="rail":
        emit("Fit","Construct a contextual baseline","32 normal crossings train a model of speed, temperature, rain and section. Reserve 16 for validation.")
        audio,meta,truth=rail.generate(seed,case,cfg.rain)
        plan.update(method="regression",meta=meta,band=[2000,5000])
        grid,model=verify.rail_model(audio,plan,"survey")
        candidates=verify.rail_candidates(grid)
        emit("Validate","Compare against the mean",f"Mean absolute error · constant {model['errors'][0]:.2f} dB · contextual {model['errors'][1]:.2f} dB. "
             + ("Adopt regression." if model["used"] else "Keep constant reference."))
        pick,source=planner.propose(cfg.provider,
            "Which rail hypothesis best separates vehicle vs fixed section? Pick an id among the first "
            "three candidates for a fresh crossing test. Prefer the most repeated large gain. "
            "Give one brief falsifiable prediction, no verdict.",
            dict(site=cfg.note,candidates=candidates),
            dict(id=candidates[0]["id"],reason="Check whether the same train or section stands out on a second set of passes."))
        target=pick["id"] if pick["id"] in [c["id"] for c in candidates[:3]] else candidates[0]["id"]
        plan.update(id=target,candidates=candidates)
        emit("Plan",f"Cross-check {target}",pick["reason"][:240],source)
        lock(plan, f"{target} must recur in 3/4 crossings on both passes at ≥5 dB. Allow one other outlier per pass.")
        i,j=np.unravel_index(grid.argmax(),grid.shape)
        playable={"Observed":meta[48+4*i+j]["key"],"Reference":meta[4*i+j]["key"],"Repeat":meta[64+4*i+j]["key"]}
    else:
        spec,capture,truth=operator(cfg,seed,case)
        if keep:
            keep(capture)
        plan.update(spec=spec,rain=cfg.rain)
        if cfg.asset=="plant":
            emit("Place","Optimize microphone positions",f"Evaluated {spec['search']:,} layouts. Longest nearest-mic path is {spec['reach']} m.")
        audio={}
        def add(name,i,rec):
            for mic,x in rec.items():
                audio[f"{name}_{i}_{mic}"]=x
        emit("Fit","Map shaft frequencies",f"{len(spec['components'])} components · {len(spec['mics'])} microphones. Compare three normal and three survey windows.")
        for i in range(3):
            add("ref",i,capture(i,False))
            add("survey",i,capture(i+3))
        ranked=verify.survey_rack(audio,spec)
        best=ranked[0]
        control=next(r["id"] for r in reversed(ranked) if r["id"]!=best["id"])
        emit("Explore",f"Leading candidate · {best['id']}",f"Envelope peak changed by {best['gain']:+.1f} dB at {best['mic']}. Compare against a different machine.")
        pick,source=planner.propose(cfg.provider,
            "Choose candidate id with strongest repeated bearing excess and a different low-gain control component. "
            "Give a short falsifiable prediction. Permitted action is simulated isolation only.",
            dict(site=cfg.note,ranked=ranked),
            dict(id=best["id"],control=control,reason="A source-specific peak should disappear only when its own motor stops."))
        best=next((x for x in ranked if x["id"]==pick["id"]),best)
        valid={r["id"] for r in ranked}-{best["id"]}
        proposed=pick["control"] if pick["control"] in valid else None
        control=proposed or sorted(valid)[0]
        # Identical shaft signatures are unidentifiable without another experiment.
        order=verify.BEARINGS[best["kind"]][0]
        tied={x["id"] for x in ranked if x["kind"]==best["kind"] and abs(x["rpm"]-best["rpm"])*order/60<6}
        probes=[]
        if len(tied)>1 and best["gain"]>=4:
            emit("Ambiguity",f"{len(tied)} overlapping signatures","Test groups of simulated motors before choosing a single target. Confirmation uses new audio.")
            remaining=sorted(tied)
            while len(remaining)>1:
                group=remaining[:len(remaining)//2]
                key=f"split{len(probes)}"
                paired=[capture(30+len(probes),True,off)[best["mic"]] for off in (None,group)]
                audio[key+"_on"],audio[key+"_off"]=paired
                delta=round(verify.rack_score(paired[0],32000,best["rpm"],best["kind"])-verify.rack_score(paired[1],32000,best["rpm"],best["kind"]),2)
                remaining=group if delta>=5 else remaining[len(group):]
                probes.append(dict(off=group,drop=delta,remaining=remaining))
                emit("Probe",f"Isolate {', '.join(group)}",f"Peak drop {delta:+.1f} dB. Remaining candidates: {', '.join(remaining)}.")
            best={**best,"id":remaining[0]}
            emit("Log","Group-test summary",
                 f"{len(probes)} split(s) over {len(tied)} identical-signature machines. "
                 + "; ".join(f"off {','.join(p['off'])}: {p['drop']:+.1f} dB" for p in probes)
                 + f". Source: {best['id']}; peers judged healthy: {', '.join(sorted(tied-{best['id']})) or 'none'}.")
        healthy=tied-{best["id"]}
        policy,basis=pick_control(spec,best,best["mic"],healthy)
        if proposed!=policy:
            emit("Control",f"Control set to {policy}" + (f" (proposal {proposed} overridden)" if proposed else ""),
                 f"Fixed rule applied before confirmation: {basis}. A different-type or nearby control can shift the "
                 "band by masking, so it is not a valid comparison.",source)
        else:
            emit("Control",f"Control {policy} meets the rule",basis+".")
        control=policy
        plan.update(**best,control=control,method="envelope",ranked=ranked,probes=probes)
        reason=pick["reason"][:240] if not probes else f"The group tests narrowed the source to {best['id']}. Compare against {control} on independent noise seeds."
        emit("Plan",f"Isolate {best['id']} · control {control}",reason,source)
        lock(plan, "Expect a ≥5 dB drop for the candidate and ≤3 dB change for the control in at least two fresh pairs.")
        for i in range(3):
            for label,off in (("on",None),("off",best["id"]),("control",control)):
                add(label,i,capture(i+6,True,off))
        playable={key:f"{name}_0_{best['mic']}" for key,name in
                  (("Observed","on"),("Reference","ref"),("Suspect off","off"),("Control off","control"))}
    emit("Check","Recompute from PCM","The checker uses the locked plan and recordings. It has no access to the hidden label.")
    verdict=verify.verify(audio,plan)
    emit("Result",verdict["subject"],verdict["detail"])
    return plan,audio,verdict,truth,playable
