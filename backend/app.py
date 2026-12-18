"""Local-only web console and experiment runner."""
from concurrent.futures import ThreadPoolExecutor
import io
import secrets
from threading import Lock
from time import time
from typing import Literal
from urllib.parse import urlsplit

import numpy as np
from fastapi import FastAPI, Request, HTTPException, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from scipy.io import wavfile
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import agent, challenge, planner, receipt, refine, report, verify, site

app=FastAPI(title="Auscult")
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost","[::1]"])
pool=ThreadPoolExecutor(max_workers=2)
guard=Lock()
runs={}
twins={}
Provider=Literal["auto","grok","local"]
Asset=Literal["rail","rack","pump","fan","custom","plant"]


@app.middleware("http")
async def local(request:Request, call_next):
    origin=request.headers.get("origin")
    if origin and urlsplit(origin).netloc!=request.headers.get("host"):
        return Response(status_code=403)
    result=await call_next(request)
    result.headers["X-Content-Type-Options"]="nosniff"
    result.headers["X-Frame-Options"]="DENY"
    if request.url.path.startswith("/api"):
        result.headers["Cache-Control"]="no-store"
    return result


class Setup(BaseModel):
    asset:Asset="pump"
    note:str=Field(default="",max_length=800)
    provider:Provider="grok"
    layout:site.Layout|None=None


class Experiment(Setup):
    case:str="anomaly"
    index:int=Field(default=0,ge=0,le=3)
    target:int=Field(default=0,ge=0,le=12)
    fans:int=Field(default=6,ge=2,le=6)
    rpm:int=Field(default=0,ge=0,le=4800)
    rain:bool=False
    method:Literal["auto","spectral","envelope"]="auto"


def wav(x,sr):
    buf=io.BytesIO()
    wavfile.write(buf,sr,(np.clip(x,-1,1)*32767).astype("<i2"))
    return Response(buf.getvalue(),media_type="audio/wav")


@app.get("/api/status")
def status():
    return dict(planner=planner.status(),assets=agent.ASSETS,cases=agent.CASES)


@app.post("/api/setup")
def setup(cfg:Setup):
    try:
        return site.configure(cfg.note,cfg.asset,cfg.provider,cfg.layout)
    except ValueError:
        raise HTTPException(422,"Describe 2–12 pumps, fans or gearboxes, 1–4 microphones and a 3–100 m room.")


def fit_twin(job,cfg):
    def emit(entry,meta=None):
        if meta:
            job["meta"]=meta
        job["rounds"].append(entry)
    try:
        job["result"]=refine.run(cfg.layout,cfg.note,cfg.provider,emit,secrets.randbits(31))
        job["status"]="done"
    except Exception:
        import traceback
        traceback.print_exc()
        job.update(status="error",error="Twin refinement failed. Check the local server log.")


@app.post("/api/refine")
def start_refine(cfg:Setup):
    if not cfg.layout or not 2<=sum(g.count for g in cfg.layout.groups)<=12:
        raise HTTPException(400,"Commission a site before refining its twin")
    with guard:
        if any(t["status"]=="running" for t in twins.values()):
            raise HTTPException(429,"Another twin is being refined")
        while len(twins)>=4:
            twins.pop(next(iter(twins)))
        key=secrets.token_hex(8)
        job=twins[key]=dict(status="running",rounds=[],meta=None,result=None)
        pool.submit(fit_twin,job,cfg)
    return {"id":key}


@app.get("/api/refine/{key}")
def inspect_refine(key:str):
    if key not in twins:
        raise HTTPException(404,"Refinement expired")
    return twins[key]


@app.get("/api/reference/{asset}")
def preview(asset:Asset):
    if asset not in ("fan","pump"):
        raise HTTPException(400,"Only field reference recordings are available")
    return wav(agent.reference(asset)["ref0"],16000)


def worker(job,cfg,uploaded):
    def emit(stage,title,detail,source=""):
        job["events"].append(dict(stage=stage,title=title,detail=detail,source=source,
                                  elapsed=round(time()-job["start"],2)))
    def lock(plan,text):
        job["commitment"]=verify.digest(plan)
        emit("Lock","Prediction locked",text)
    try:
        plan,audio,verdict,truth,play=agent.judge(cfg,emit,lock,uploaded,
                                                    keep=lambda capture:job.update(capture=capture))
        cert=receipt.create(plan,job["commitment"],audio,verdict,job["events"])
        job.update(cert=cert,audio=audio,truth=truth,play=play,status="done")
    except Exception:
        import traceback
        traceback.print_exc()
        job.update(status="error",error="Experiment failed. Check the local server log.")


def start(cfg,uploaded=None):
    if cfg.asset=="plant" and (not cfg.layout or not 2<=sum(g.count for g in cfg.layout.groups)<=12):
        raise HTTPException(400,"Commission a site before running its simulation")
    if cfg.case not in agent.CASES[cfg.asset] or (cfg.asset=="custom") != bool(uploaded):
        raise HTTPException(400,"Choose a valid source and experiment")
    if 0<cfg.rpm<1200:
        raise HTTPException(400,"RPM must be 1200–4800")
    with guard:
        if sum(r["status"]=="running" for r in runs.values())>=2:
            raise HTTPException(429,"Two investigations already active")
        while len(runs)>=12:
            runs.pop(next(k for k,r in runs.items() if r["status"]!="running"))
        key=secrets.token_hex(8)
        job=runs[key]=dict(start=time(),events=[],status="running",commitment=None)
        pool.submit(worker,job,cfg,uploaded)
    return {"id":key}


@app.post("/api/runs")
def launch(cfg:Experiment):
    return start(cfg)


@app.post("/api/recording")
async def recording(request:Request, provider:Provider="local", method:Literal["auto","spectral","envelope"]="auto"):
    # Two ten-second mono float32 buffers from browser decoding, 16 kHz.
    data=bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data)>1280000:
            raise HTTPException(413,"Expected two ten-second clips")
    if len(data)!=1280000:
        raise HTTPException(400,"Expected two ten-second clips")
    x=np.frombuffer(data,"<f4").copy()
    if not np.isfinite(x).all() or abs(x).max()>2:
        raise HTTPException(400,"Invalid audio")
    audio={f"ref{i}":v for i,v in enumerate(np.split(x[:160000],5))}
    audio["sample"]=x[160000:]
    from urllib.parse import unquote
    note=unquote(request.headers.get("x-site-note",""))[:800]
    return start(Experiment(asset="custom",note=note,case="recording",provider=provider,method=method),audio)


def get(key,complete=True):
    job=runs.get(key)
    if not job:
        raise HTTPException(404,"Run expired")
    if complete and job["status"]!="done":
        raise HTTPException(409,"Run incomplete")
    return job


@app.get("/api/runs/{key}")
def inspect_run(key:str):
    job=get(key,False)
    response={k:job[k] for k in ("status","events","commitment")}
    if job["status"]=="done":
        cert=job["cert"]
        response.update(verdict=cert["verdict"],plan={k:v for k,v in cert["plan"].items() if k!="meta"},
                        clips=list(job["play"]),count=len(cert["recordings"]))
    elif job["status"]=="error":
        response.update(error=job["error"])
    return response


@app.get("/api/runs/{key}/clip/{name}")
def clip(key:str,name:str):
    job=get(key)
    if name not in job["play"]:
        raise HTTPException(404,"Unknown recording")
    return wav(job["audio"][job["play"][name]],job["cert"]["plan"]["sr"])


@app.get("/api/runs/{key}/reveal")
def reveal(key:str):
    job=get(key)
    truth,verdict=job["truth"],job["cert"]["verdict"]
    kind=truth["kind"]
    if kind=="unlabelled":
        match=None
    elif truth["id"]:
        match=truth["id"]==verdict.get("id")
    elif kind=="transient":
        match=verdict["status"]!="supported"
    else:
        match=verdict["status"]==("supported" if kind=="anomaly" else "nominal")
    return {**truth,"match":match}


@app.post("/api/runs/{key}/replay")
def recheck(key:str, tamper:bool=False):
    job=get(key)
    if tamper:
        changed=job["audio"].copy()
        name=next(iter(job["play"].values()))
        changed[name]=changed[name].copy()
        changed[name][0]+=np.float32(.001)
        return receipt.replay(job["cert"],changed)
    return receipt.replay(job["cert"],job["audio"])


@app.get("/api/runs/{key}/evidence")
def download(key:str):
    job=get(key)
    return Response(receipt.bundle(job["cert"],job["audio"]),media_type="application/zip",
                    headers={"Content-Disposition":f'attachment; filename="auscult-{key}.zip"'})


@app.get("/api/runs/{key}/report")
def download_report(key:str):
    job=get(key)
    return Response(report.render_report(job["cert"]),media_type="text/html",
                    headers={"Content-Disposition":f'attachment; filename="auscult-{key}-report.html"'})


class SpeedChoice(BaseModel):
    multiplier:float


class SpeedCommitment(BaseModel):
    commitment:str=Field(max_length=64)


challenge_slot=Lock()


def challenge_state(key):
    job=get(key)
    reason=challenge.unavailable(job["cert"]["plan"],job["cert"]["verdict"])
    if not reason and not job.get("capture"):
        reason="The simulator state for this run is no longer available."
    with guard:
        state=job.setdefault("challenge",dict(pending=None,attempts=[]))
    return job,state,reason


def challenge_view(n,attempt):
    cert=attempt["cert"]
    return dict(number=n,plan=cert["plan"],commitment=cert["commitment"],verdict=cert["verdict"],
                count=len(cert["recordings"]))


def challenge_attempt(key,n):
    attempts=challenge_state(key)[1]["attempts"]
    if not 1<=n<=len(attempts):
        raise HTTPException(404,"Unknown challenge")
    return attempts[n-1]


@app.get("/api/runs/{key}/challenge")
def challenge_options(key:str):
    job,state,reason=challenge_state(key)
    if reason:
        return dict(eligible=False,reason=reason)
    plan=job["cert"]["plan"]
    return dict(eligible=True,id=plan["id"],control=plan["control"],mic=plan["mic"],
                rpm=challenge.component(plan,plan["id"])["params"]["rpm"],options=challenge.options(plan),
                rule=challenge.RULE_TEXT,assumptions=challenge.ASSUMPTIONS,limit=challenge.MAX_TRIALS,
                attempts=[challenge_view(i+1,a) for i,a in enumerate(state["attempts"])])


@app.post("/api/runs/{key}/challenge/lock")
def challenge_lock(key:str,cfg:SpeedChoice):
    job,state,reason=challenge_state(key)
    if reason:
        raise HTTPException(409,reason)
    try:
        plan=challenge.prepare(job["cert"]["plan"],job["cert"]["commitment"],cfg.multiplier,len(state["attempts"]))
    except ValueError as error:
        raise HTTPException(400,str(error))
    pending=dict(plan=plan,commitment=verify.digest(plan),locked_at=time())
    state["pending"]=pending
    return dict(plan=plan,commitment=pending["commitment"])


@app.post("/api/runs/{key}/challenge/measure")
def challenge_measure(key:str,cfg:SpeedCommitment):
    job,state,reason=challenge_state(key)
    if reason:
        raise HTTPException(409,reason)
    if not challenge_slot.acquire(blocking=False):
        raise HTTPException(429,"Another speed challenge is recording")
    try:
        pending,attempts=state["pending"],state["attempts"]
        if not pending or pending["commitment"]!=cfg.commitment or pending["plan"]["trial"]!=len(attempts):
            raise HTTPException(409,"Lock a prediction before measuring")
        audio=challenge.measure(pending["plan"],pending["commitment"],job["capture"])
        prior=[dict(multiplier=a["cert"]["plan"]["multiplier"],status=a["cert"]["verdict"]["status"]) for a in attempts]
        cert=challenge.create(pending["plan"],pending["commitment"],audio,pending["locked_at"],time(),prior)
        attempts.append(dict(cert=cert,audio=audio))
        if state["pending"] is pending:
            state["pending"]=None
        return challenge_view(len(attempts),attempts[-1])
    finally:
        challenge_slot.release()


@app.get("/api/runs/{key}/challenge/{n}/clip/{name}")
def challenge_clip(key:str,n:int,name:str):
    attempt=challenge_attempt(key,n)
    if name not in attempt["audio"]:
        raise HTTPException(404,"Unknown recording")
    return wav(attempt["audio"][name],attempt["cert"]["plan"]["sr"])


@app.post("/api/runs/{key}/challenge/{n}/replay")
def challenge_replay(key:str,n:int,tamper:bool=False):
    attempt=challenge_attempt(key,n)
    audio=attempt["audio"]
    if tamper:
        audio={**audio,"shift_0":audio["shift_0"].copy()}
        audio["shift_0"][0]+=np.float32(.001)
    return challenge.replay(attempt["cert"],audio)


@app.get("/api/runs/{key}/challenge/{n}/evidence")
def challenge_evidence(key:str,n:int):
    attempt=challenge_attempt(key,n)
    return Response(challenge.bundle(attempt["cert"],attempt["audio"]),media_type="application/zip",
                    headers={"Content-Disposition":f'attachment; filename="auscult-speed-{n}.zip"'})


app.mount("/",StaticFiles(directory=agent.ROOT/"web",html=True),name="web")
