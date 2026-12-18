"""Compile typed acoustic programs. LLM output is data, never executed as code."""
from functools import lru_cache

import numpy as np

from . import planner,verify


@lru_cache(maxsize=4)
def _demo_bank(asset,method):
    from .agent import reference
    return make_bank(reference(asset),method)


def make_bank(audio,method):
    return np.stack([verify.features(x,16000,method) for key,x in audio.items() if key.startswith("ref")])


def _screen(bank,x,band):
    # Fast survey using only normal calibration clips and the first two new seconds.
    ref=verify.band_view(bank,band)
    values=verify.distance(ref,ref.reshape(-1,ref.shape[-1]))
    limit=max(.5,float(np.percentile(values,90)))
    observed=verify.distance(ref,verify.band_view(x,band))
    return round(float(np.median(observed)/limit),3)


def propose(cfg,audio,emit):
    if cfg.asset in ("pump","fan") and cfg.method=="auto":
        # Chosen on development clips and frozen before the held-out clips were scored.
        emit("Explore","Measure steadiness per band","96 bands from 40 to 7900 Hz. A healthy machine is steady, so sudden jumps matter more than tone.")
        emit("Plan","Use the fixed analyzer","Both fresh halves must be less steady than nine in ten reference halves.","local")
        return dict(method="unsteadiness",band=[verify.MEL_LO,verify.MEL_HI],top=verify.MELS)
    survey=[]
    banks={}
    samples={}
    for mode in ("spectral","envelope"):
        if cfg.method not in ("auto",mode):
            continue
        bank=_demo_bank(cfg.asset,mode) if cfg.asset!="custom" else make_bank(audio,mode)
        x=verify.features(audio["sample"][:32000],16000,mode)
        samples[mode]=x
        banks[mode]=bank
        bands=[[0,250],[250,500],[500,1000],[0,1000]]
        if mode=="spectral":
            bands += [[1000,2000],[2000,4000],[4000,8000],[0,8000]]
        for band in bands:
            survey.append(dict(method=mode,band=band,ratio=_screen(bank,x,band)))
    survey.sort(key=lambda t:-t["ratio"])
    lead=survey[0]
    emit("Explore",f"Surveyed {len(survey)} frequency ranges",
         f"Peak survey ratio {lead['ratio']:.2f}× in {lead['band'][0]}–{lead['band'][1]} Hz. Only the first two seconds were opened.")
    default=dict(method=lead["method"],low=lead["band"][0],high=lead["band"][1],top=3,
                 reason="Follow the strongest repeatable change on the remaining eight seconds.")
    proposal,source=planner.propose(cfg.provider,
        "Design a signal analyzer. Return method, low and high Hz, top (integer 1–5 bins to pool), "
        "and a short, testable rationale under 140 characters. Use a high survey ratio, consider site "
        "notes. Spectral targets up to 8000 Hz, envelope modulation up to 1000 Hz. "
        "You can refine the band (min width 125 Hz). Do not predict a failure mechanism.",
        dict(asset=cfg.asset,site=cfg.note,available_methods=list(banks),survey=survey),default)
    if not (proposal["method"] in banks and 0<=proposal["low"]<=proposal["high"]-125 and
            proposal["high"]<=(8000 if proposal["method"]=="spectral" else 1000) and 1<=proposal["top"]<=5):
        proposal,source=default,"local"
    emit("Plan","Compile the analyzer",proposal["reason"][:220],source)
    attempts=[]
    for choice in [proposal]+[dict(method=s["method"],low=s["band"][0],high=s["band"][1],top=3) for s in survey[:3]]:
        band=[choice["low"],choice["high"]]
        method=choice["method"]
        k=choice["top"]
        bank,limit,fp=verify.field_fit(banks[method],band,k)
        attempts.append(dict(method=method,band=band,top=k,normal_alerts=round(fp,4)))
        if fp<=.15:
            break
        emit("Reject","Too many reference alerts",f"{fp:.0%} of held-out normal clips triggered. Testing a different band.")
    emit("Validate",f"{method.capitalize()} · {band[0]}–{band[1]} Hz",
         f"Pool {k} peaks. Held-out normal alert rate {fp:.1%}. Lock threshold at {limit:.2f}.")
    return dict(method=method,band=band,top=k,survey=survey,attempts=attempts)
