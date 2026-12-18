# Auscult

**An autonomous agent that looks after pumps and fans by sound. It builds a digital twin from the spec sheet, corrects it until it matches, finds failing machines, tries to prove itself wrong, and then keeps listening.**

![The agent's twin, corrected by sound](docs/img/twin.png)

**Run `.\run.ps1` and open http://127.0.0.1:8000 to watch the agent work.** Nobody has to touch the mouse. It plays back one recorded run planned by Grok 4.7, followed by 26 simulated weeks of monitoring. All audio in it is simulated.

## The lifecycle

This is not a one-time build. Commissioning is the first turn of a loop that keeps running.

```mermaid
flowchart LR
    A[Commission<br/>sheet to trusted twin] --> S[Place the microphones]
    S --> W[Watch through them<br/>every week]
    W --> D{What changed?}
    D -- nothing --> W
    D -- the site drifted --> U[Refine the twin again<br/>adopt only if confident]
    U --> W
    D -- a bearing line rose --> F[Freeze the twin<br/>open a case]
    F --> I[Investigate by itself<br/>and name the machine]
    I --> P[A person repairs<br/>the machine]
    P --> Z[Line back to normal<br/>close the case]
    Z --> W
```

![Twenty-six weeks of monitoring](web/demo/lifecycle.svg)

The agent improves its own twin, but only through a gate:

- **Drift is learned.** In week 7 the simulated pumps start carrying more load. By week 8 the agent has refined its twin and adopted version 2.
- **Faults are not.** From week 14 a bearing in Pump 3 wears. The agent opens a case in week 15 and freezes the twin, so the fault never becomes the new normal.
- **An alarm is only a hint.** Through the ceiling microphones the line looked loudest for Pump 2. The case started an investigation by itself, which named Pump 3, the machine that was really worn.
- **Nothing is adopted on trust.** A new twin replaces the old one only if it meets the confidence limit on clips it has not seen. Otherwise the old one stays and a person is asked.

`python -m backend.lifecycle` reproduces this chart. It listens through the three microphones the agent placed, with local rules as the planner. Refining the twin again needs new clips beside each machine. The repair is part of the simulated story.

## One turn of the loop in detail

```mermaid
flowchart LR
    S[Spec sheet] --> T
    subgraph R[1 · Refine the twin]
        T[Simulate the twin] --> C[Compare with the site's sound]
        C --> G{{Grok names one theory}}
        G --> E[Code estimates the values]
        E --> V{Lower error on<br/>validation clips?}
        V -- yes, keep --> T
        V -- no, reject --> G
    end
    C -- as close as the site<br/>is to itself --> M[2 · Place the sensors]
    subgraph I[3 · Investigate]
        L[Listen] --> P{{Grok proposes a suspect}}
        P --> H[Switch off half the suspects<br/>and listen again]
        H --> K[Lock the plan with SHA-256]
        K --> N[Record new audio]
        N --> X[Independent checker]
    end
    M --> L
    X --> B[4 · Try to break the claim<br/>by changing the motor's speed]
```

Hexagons are the only places a language model acts. It proposes, code measures, and the checker decides. No model ever returns a verdict.

| Step | Who decides | Evidence kept |
|---|---|---|
| Refine | Grok picks the theory. Validation clips accept or reject it | Error after every round, rejected theories included |
| Place sensors | Exhaustive search over 24 positions | Number of layouts and the worst distance |
| Investigate | Grok proposes. A fixed rule picks the control | SHA-256 of the plan, made before the test audio is recorded |
| Check | `backend/verify.py`, which sees only the plan and the audio | Every recording's hash. One changed sample is rejected |

## How the twin knows when to stop

A spec sheet is never quite right. Motors slip below their nameplate speed, blade counts are wrong, some machines are louder. The agent starts from the sheet, records four seconds beside each machine and corrects one thing at a time.

![Refinement rounds](docs/img/refine.png)

It stops when the mismatch is within 15% of the difference between **two recordings of the site itself**. No twin can do better than that. A separate set of clips, opened once at the end, then decides whether the agent may call the twin confident.

| | Spec sheet | Refined twin | Site against itself |
|---|---|---|---|
| Recorded Grok run, error on unseen clips | 3.11 dB | **1.21 dB** | 1.06 dB |
| Median of 20 other simulated sites, local rules | 3.53 dB | **1.19 dB** | 1.05 dB |

The sheet's error is measured on the validation clips, the twin's on the test clips. In the recorded run Grok's second theory, a wrong fan blade count, made things worse and was rejected. Across the 20 sites the twin found all 120 hidden blade and vane counts, and every motor speed to within 10 rpm. All 20 met the confidence limit. One of five earlier development sites did not, and the agent said so.

The site here is our own simulator with hidden parameters. This shows that the loop recovers what it was not told. It does not show how well it would work in a real plant.

## How good is the investigation?

![Benchmark outcomes](docs/img/benchmark.svg)

On real held-out recordings the detector found 4 of 8 pump faults and 1 of 8 fan faults, with no false alarms on 16 healthy clips. It looks for machines that have become unsteady, which suits pumps better than fans. The earlier version found 4 and 0 and raised two false alarms. Full tables are in [EVALUATION.md](EVALUATION.md).

![Verdict with evidence](docs/img/result.png)

## Run it

```powershell
.\run.ps1
```

| Address | What you get |
|---|---|
| http://127.0.0.1:8000 | The recorded autonomous run. Works offline and makes no model calls |
| http://127.0.0.1:8000/?demo=loop | The same, repeating, for a booth |
| http://127.0.0.1:8000/?lab | The manual workbench with real pump and fan recordings |

Next or → jumps to the next caption, Space pauses, and Esc opens the lab. To present at your own pace, pause and press Next. [DEMO.md](DEMO.md) has the pitch and the hard questions.

To record a new run with your own Grok login:

```powershell
$env:AUSCULT_TIMEOUT="75"; .\run.ps1
```

```powershell
.\.venv\Scripts\python.exe tools\record_demo.py --provider grok
```

## Beyond pumps and fans

We focus on pumps and fans because those are the machines we have real recordings for. The loop itself only needs a sound model for each machine type. The repository already holds simulated gearbox, server rack and rail network versions, with tests, but they are not part of the demo.

## Limits

- The twin, rack, rail and site results use simulations we wrote. They say nothing about real equipment.
- The twin and the hidden site share one sound model, so the loop only has to find parameters, not missing physics. The investigation uses the twin's fitted speeds. Blade counts and loudness are not carried over.
- Grok 4.7 is the only model. One answer took 23 to 44 s under load, so the live limit is 45 s (`AUSCULT_TIMEOUT`). After a timeout the app uses local rules and says so.
- Monitoring runs on simulated weeks. No physical sensor is connected, and one script with one seed gives no false-alarm rate.
- Thresholds are fixed and not calibrated on independent data. A single microphone channel cannot locate a part.
- Runs live in server memory, up to twelve. At most 24 model calls per server process (`AUSCULT_CALLS`).
- Reference audio is CC BY-NC-SA 4.0, see [recordings/README.md](recordings/README.md).

## More

[METHODS.md](METHODS.md) explains the checker and the twin. [CHALLENGE.md](CHALLENGE.md) covers the speed test. [BUILD.md](BUILD.md) has the build log, tests and recovery steps.

`tools/fetch_audio.py` re-creates the held-out set from the DCASE archives on Zenodo. It needs `pip install remotezip`.
