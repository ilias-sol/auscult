"""Commission a synthetic site from bounded, inspectable component definitions."""
from itertools import combinations
import re
import math
import numpy as np
from pydantic import BaseModel,Field
from typing import Literal

from . import planner

SPEEDS={"pump":1450,"fan":2800,"gearbox":1800}
WORDS="zero one two three four five six seven eight nine ten eleven twelve".split()


class Group(BaseModel):
    type:Literal["pump","fan","gearbox"]
    count:int=Field(ge=1,le=12,strict=True)
    rpm:int=Field(default=0,ge=0,le=4800,strict=True)


class Layout(BaseModel):
    name:str=Field(max_length=56,default="Machine room")
    groups:list[Group]=Field(min_length=1,max_length=12)
    mics:int=Field(ge=1,le=4,default=2)
    width:float=Field(ge=3,le=100,default=12)
    depth:float=Field(ge=3,le=100,default=8)


def design(layout):
    """Minimax placement over all 1..4 sensor subsets of a 6 x 4 ceiling lattice."""
    kinds=[(g.type,g.rpm) for g in layout.groups for i in range(g.count)]
    if not 2<=len(kinds)<=12:
        raise ValueError("A simulated site needs 2 to 12 rotating machines.")
    width,depth=layout.width,layout.depth
    cols=min(len(kinds),max(2,round(math.sqrt(len(kinds)*width/depth))))
    rows=math.ceil(len(kinds)/cols)
    components=[]
    counts={name:0 for name in SPEEDS}
    for i,(kind,requested) in enumerate(kinds):
        number=counts[kind]+1
        counts[kind]=number
        rpm=requested or SPEEDS[kind]+(number-1)*131
        if not 300<=rpm<=4800:
            raise ValueError("Use 300–4800 rpm.")
        loc=[round((i%cols+.5)*width/cols,3),round((i//cols+.5)*depth/rows,3),.65]
        components.append(dict(id=kind+str(number),type=kind,label=f"{kind.title()} {number}",
                               position=loc,params=dict(rpm=rpm)))
    positions=np.array([c["position"] for c in components])
    lattice=np.array([[(i+.5)*width/6,(j+.5)*depth/4,1.8] for i in range(6) for j in range(4)])
    dist=np.linalg.norm(lattice[:,None]-positions,axis=-1)
    choices=np.array(list(combinations(range(24),layout.mics)))
    residual=dist[choices].min(axis=1)
    best=np.lexsort((residual.mean(axis=1),residual.max(axis=1)))[0]
    mics=[dict(id=f"m{i+1}",label=f"Mic {i+1}",position=lattice[j].round(3).tolist())
          for i,j in enumerate(choices[best])]
    return dict(name=layout.name,components=components,mics=mics,kind="plant",sample_rate=32000,
                width=width,depth=depth,ambient={"level_db":-52},search=len(choices),
                reach=round(float(residual[best].max()),2))


def parse_numbers(note):
    for i,w in enumerate(WORDS):
        note=re.sub(r"\b"+w+r"\b",str(i),note)
    return note


def configure(note,current,provider,previous=None):
    text=parse_numbers(note.lower())
    hints={"rack":r"server|rack","rail":r"rail|train|track|bogie","pump":r"pump",
           "fan":r"fan","custom":r"compressor|turbine|boiler"}
    asset=next((k for k,p in hints.items() if re.search(p,text)),current)
    groups=[]
    for match in re.finditer(r"(?:(\d+)\s+)?(?:centrifugal |axial |exhaust |cooling |water )?(pump|fan|gearbox)(?:es|s)?\b(?:\s+(?:at\s+)?(\d{3,4})\s*rpm)?",text):
        groups.append(dict(type=match[2],count=int(match[1] or 1),rpm=int(match[3] or 0)))
    count=sum(g["count"] for g in groups)
    if count>=2 and not re.search("rack|server|rail",text):
        asset="plant"
    prev=previous.model_dump() if previous else {}
    if previous and (not groups or "add " in text) and not re.search("rack|server|rail",text):
        asset="plant"
        groups=prev["groups"]+groups
    dimensions=re.search(r"(\d+(?:\.\d+)?)\s*m?\s*(?:x|×|by)\s*(\d+(?:\.\d+)?)",text)
    sensors=re.search(r"(\d+)\s*(?:mic|sensor)",text)
    rpm=re.search(r"(\d{3,4})\s*rpm",text)
    default=dict(asset=asset,fans=count or 6,rpm=int(rpm[1]) if rpm and asset=="rack" else 0,
        rain="rain" in text and "no rain" not in text,method="envelope" if re.search("impact|envelope|modulation",text) else "auto",
        name=prev.get("name","Machine room"),groups=groups,
        width=int(float(dimensions[1])) if dimensions else round(prev.get("width",12)),
        depth=int(float(dimensions[2])) if dimensions else round(prev.get("depth",8)),
        mics=int(sensors[1]) if sensors else prev.get("mics",2),
        question="Which machines run together?",
        placement="Compare microphones at fixed operating speeds before changing the load.")
    result,source=planner.propose(provider,
        "Commission a monitoring site. Choose asset plant for a new room of 2–12 rotating machines. "
        "Only for plant, specify groups as a list of {type: pump|fan|gearbox, count:int, rpm:int}; "
        "use rpm 0 if unknown for distinct simulated speeds. Infer a short functional name, dimensions "
        "in whole metres, 1–4 microphones. Apply incremental changes to previous site. Other assets "
        "are rack (2–6 server fans), rail, pump, fan (single demo machines), custom (other WAV input). "
        "Method auto, spectral or envelope. Give one short useful question and one specific measurement "
        "suggestion for that site. Do not invent extra machines.",
        dict(site=note,current=current,previous=prev),default)
    if result["asset"] not in ("plant","rack","fan","pump","rail","custom"):
        result["asset"]=asset
    result["fans"]=min(6,max(2,result["fans"]))
    result["rpm"]=min(4800,max(1200,result["rpm"])) if result["rpm"] else 0
    if result["method"] not in ("auto","spectral","envelope"):
        result["method"]="auto"
    if result["asset"]=="plant":
        try:
            layout=Layout.model_validate(result)
            spec=design(layout)
        except ValueError:
            layout=Layout.model_validate(default)
            spec=design(layout)
            source="local"
        result.update(layout=layout.model_dump(),spec=spec)
    return {**result,"source":source}
