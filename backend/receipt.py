"""Downloadable, replayable evidence. Run python -m backend.receipt <file.zip>."""
import io
import json
import sys
import zipfile

import numpy as np

from . import verify


def create(plan, lock, audio, verdict, events):
    assert verify.digest(plan)==lock
    return dict(plan=plan,commitment=lock,recordings=verify.manifest(audio),verdict=verdict,
                version=verify.VERSION,events=events)


def replay(receipt, audio):
    if receipt["version"] != verify.VERSION:
        return {"ok":False,"error":"Checker version differs"}
    if verify.digest(receipt["plan"])!=receipt["commitment"]:
        return {"ok":False,"error":"Plan changed"}
    if verify.manifest(audio)!=receipt["recordings"]:
        return {"ok":False,"error":"PCM changed"}
    verdict=verify.verify(audio,receipt["plan"])
    return {"ok":verify.digest(verdict)==verify.digest(receipt["verdict"]),
            "count":len(audio),"verdict":verdict}


def bundle(receipt,audio):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w") as archive:
        archive.writestr("receipt.json",json.dumps(receipt,indent=2,ensure_ascii=False))
        for name,x in audio.items():
            archive.writestr(f"audio/{name}.f32",x.astype("<f4").tobytes())
        if receipt["plan"]["asset"] in ("fan","pump"):
            from pathlib import Path
            archive.write(Path(__file__).resolve().parents[1]/"recordings"/"README.md","ATTRIBUTION.md")
    return buf.getvalue()


def read_bundle(path):
    with zipfile.ZipFile(path) as archive:
        receipt=json.loads(archive.read("receipt.json"))
        audio={k:np.frombuffer(archive.read(f"audio/{k}.f32"),"<f4") for k in receipt["recordings"]}
    return receipt,audio


if __name__=="__main__":
    result=replay(*read_bundle(sys.argv[1]))
    print(json.dumps(result,indent=2,ensure_ascii=False))
    sys.exit(0 if result["ok"] else 1)
