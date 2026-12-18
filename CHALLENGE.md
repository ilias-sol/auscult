# Speed challenge

A supported rack or site result names one motor. This experiment tries to break that claim: change only that motor's
simulated speed, and its bearing line must move in proportion. A fixed background line must stay put.

![The line moves with the motor's speed](docs/img/speed.png)

## Run the tests

```powershell
python -m unittest tests.test_challenge -v
python -m unittest tests.test_auscult -v
```

## Check it by hand

1. Choose **Server rack**, then **Bearing wear**, and start the investigation.
2. On a supported result, press **Speed challenge** beside Evidence.
3. Choose −20%, −10% or +15%. The original Hz, predicted Hz and fixed-background alternative appear before any recording.
4. Press **Lock prediction and measure**. The panel shows the SHA-256 lock, then the measured spectrum.
5. Press **Before** and **After** to compare the audio in the main player. Try **Replay** and **Alter a copy**.
6. Press **Export**, then check the file without the server or a model:

```powershell
python -m backend.challenge auscult-speed-1.zip
```

Exit code 0 means the hashes and result were reproduced.

## Experiment

Each of three pairs uses a new noise seed from the same hidden run. There are three recordings per seed:

| Recording | Suspect | Control motor |
|---|---|---|
| `base` | original speed | original speed |
| `shift` | new speed | original speed |
| `control` | original speed | new speed |

Predicted Hz = rpm / 60 × bearing order × speed multiplier. Speeds outside 300–4800 rpm, or shifts under 8 Hz, are
not offered.

## Decision

A pair passes when all of these hold:

- The original line is at least 10 dB above its local floor at the original speed.
- The predicted line rises by at least 5 dB.
- The original line falls by at least 5 dB.
- The strongest line in the scanned range is within 3 Hz of the prediction. The search covers the whole range.
- Changing the control motor changes the original line by at most 3 dB.

| Result | Condition |
|---|---|
| `supported` | At least 2 of 3 pairs pass |
| `refuted` | In at least 2 of 3 pairs the line stays within 3 dB and 3 Hz, nothing rises at the prediction, and the control holds |
| `inconclusive` | Anything else, including silence or two simultaneous lines |

## Limits

- All audio is simulated. The speed is the commanded value, with no independent tachometer.
- Pairs share a noise seed, so real recordings would vary more.
- The result links the line to a motor. It does not prove which part is worn.
- The thresholds are engineering choices and have not been calibrated on real machines.
- Hashes reveal changes to a record. They are not a signature or a trusted timestamp.
- A run allows six attempts. Each export lists the earlier ones.
- Attempts live in server memory and are lost on restart.

## API

All paths start with `/api/runs/{id}/challenge`.

| Request | Purpose |
|---|---|
| `GET` | Eligibility, speeds, predictions and past attempts |
| `POST /lock` with `{multiplier}` | Commit to the plan and return its SHA-256 |
| `POST /measure` with `{commitment}` | Record and check the locked plan |
| `GET /{n}/clip/{base\|shift\|control}_{0..2}` | WAV audio |
| `POST /{n}/replay?tamper=false` | Recompute from stored PCM |
| `GET /{n}/evidence` | ZIP with plan, result and raw float32 audio |

The private capture callback stays in server memory. The checker receives only the locked plan and audio.
