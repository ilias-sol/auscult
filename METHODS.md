# How the checker works

## Overview

Auscult runs each investigation through survey, proposal, preregistration, fresh test and independent check. A language model may propose an analyzer or a hypothesis, but its output is validated data and is never executed. The proposal is serialized to canonical JSON and committed with a SHA-256 digest before any confirmation audio is analyzed. The checker (`backend/verify.py`) receives only the locked plan and PCM recordings. It has no access to a provider, the simulator or the hidden labels. A receipt stores the plan, commitment, per-recording PCM digests, verdict and checker version (1.1). Replay refuses to run if any of these differ, then recomputes the verdict and compares digests.

![A changed copy is rejected](docs/img/tamper.png)

## Data

| Source | Origin | Used for |
|---|---|---|
| Pump and fan, id 00 | Real recordings from MIMII, the machine data behind DCASE anomaly detection tasks. 16 kHz mono int16 | Field analyzer |
| Uploaded WAV | User supplied, unlabelled | Field analyzer |
| Server rack and generated plant | Simulated | Rack analyzer |
| Rail network | Simulated | Rail analyzer |

Results on simulated data describe the behavior of the pipeline against known injections. They are not evidence about real equipment.

## Unsteadiness analyzer (real pump and fan recordings)

This is the default for the bundled pump and fan. The clip's first two seconds are skipped and the next eight are cut into two halves. Each half becomes 96 numbers, one per mel band from 40 to 7900 Hz: the 95th minus the 50th percentile of the band's level over time, in dB. A regularized Mahalanobis distance compares it with the reference halves. The limit is the 90th percentile of the reference scores, each computed without its own clip. The outcome is *supported* when both halves exceed the limit, *nominal* when neither does, and *inconclusive* otherwise. No model takes part.

The feature, the ridge of 0.1 and the percentile were chosen from 12 variants on 42 reference and 8 labelled development clips per machine, then frozen before the held-out clips were scored.

## Field analyzer (uploaded audio)

**Features.** Audio is cut into 1 s frames on raw PCM. Spectral mode takes a Welch spectrum (4096-point segments) over 0–8 kHz. Envelope mode band-passes 1.6–7 kHz (4th-order Butterworth), takes the Hilbert envelope, removes its mean and takes a Welch spectrum up to about 1 kHz. Bins are summed in groups of four to give 15.625 Hz resolution and converted to dB.

**Score.** The normal bank is all reference frames. Each bin has a median center and a scale of 1 plus the median absolute deviation. A frame scores as the mean of its k largest absolute robust z values across the selected band (k from 1 to 5, default 3).

**Calibration.** Each reference clip is scored against a bank that excludes it. The alarm limit is the larger of 0.5 and the 90th percentile of these held-out scores. The reference alert rate is the share of held-out clips with at least 60% of seconds above the limit. A configuration with a rate above 15% is rejected.

**Exploration.** Only the first two seconds of the test clip are opened. Median score divided by the limit is computed for candidate bands (spectral 0–250, 250–500, 500–1000, 0–1000, 1000–2000, 2000–4000, 4000–8000 and 0–8000 Hz, envelope the first four). The proposer picks method, band and k from this ranking. Invalid proposals revert to the top survey entry. Up to four configurations are tried in order and the first with an acceptable alert rate is locked. The survey limit is computed without leave-one-out, so survey ratios are slightly optimistic.

**Confirmation.** The remaining seconds are split into two halves. The outcome is *supported* when at least 60% of windows in each half exceed the limit. It is *nominal* when at most 20% of all windows exceed it. Otherwise it is *inconclusive*, as it is whenever the alert rate exceeds 15% or any stream is near constant.

## Twin refinement (simulated site)

`backend/refine.py` holds two parameter sets for the same room. The site's set is hidden: shaft speeds 1 to 4.5% below the sheet, blade, vane or tooth counts drawn from common values, loudness within 5 dB and room noise 4 to 9 dB away from nominal. The twin starts from the sheet.

*Data.* Four seconds beside each machine, 0.7 m away, with everything running. Three independent sets: fit, validation and test.

*Error.* Root mean square difference in dB between site and twin spectra. It averages a 5 Hz smoothed spectrum from 60 to 1200 Hz with third-octave levels from 1.2 to 12 kHz, then averages over machines.

*Round.* The planner sees measured clues and the history, and names one theory: speed, blade count or loudness of one machine type, or room noise. Code estimates the values from the fit clips. The change is kept if validation error falls by at least 3%. Rejected theories become available again after a later change is kept.

*Stop.* The floor is the error between the site's own fit and validation clips. Refinement stops within 15% of it, after nine rounds, or when every theory has been rejected. The twin is called confident if its error on the test clips is within 25% of the floor.

*Use.* Fitted speeds, rounded to 1 rpm, define the site that is investigated next. Counts, loudness and room noise are not carried over. Both sides share one sound model, so this tests parameter recovery only.

## Monitoring (simulated site)

`backend/lifecycle.py` records once a week through the three placed microphones and applies two rules. Each machine's bearing line is read at its nearest microphone. A bearing line at least 5 dB above its commissioning level for two weeks opens a case, freezes the twin and starts the ordinary locked investigation on the fitted site, in its own simulation with the same worn machine. Otherwise, a mismatch above the confidence limit for two weeks starts a new refinement from the current twin, adopted only if it is confident. A case closes when the line falls back below 5 dB. Drift, wear and repair follow a fixed script that the rules never read. One script and one seed are shown, so this demonstrates behavior and gives no false-alarm rate.

## Sensor layout (simulated site)

Plants contain 2 to 12 machines (pump, fan, gearbox) on a cell-centered floor grid at 0.65 m height. Default speeds are 1450, 2800 and 1800 rpm, plus 131 rpm per additional unit of a type. Up to four microphones are chosen from a 6×4 ceiling lattice at 1.8 m by exhaustive search over every subset. The criterion minimizes the largest nearest-microphone distance and breaks ties on the mean. The rack uses a fixed scenario with up to six fans and two power supplies, sampled at 32 kHz.

## Rack analyzer (simulated)

A bearing signature is the envelope peak prominence in dB at the shaft frequency times a fixed bearing order (fan 3.57, pump 3.05, gearbox 4.1), measured in a band of 0.8 to 1.25 times a type-specific center frequency.

*Calibration.* Three fault-free captures per microphone.

*Exploration.* Three further captures, with the fault possibly present. Each machine is scored at its two nearest microphones, and gain is the median survey score minus the median reference score. Candidates are ranked by gain, and the control is the lowest-ranked other machine.

*Tie-breaking.* Machines of the same type whose predicted modulation frequencies differ by less than 6 Hz cannot be told apart from audio alone. If the leading gain is at least 4 dB, the tied set is halved repeatedly. In each probe the first half is switched off in a paired capture with a shared noise seed. A drop of at least 5 dB keeps that half, and otherwise the other half is kept. Probe audio is exploratory.

*Confirmation.* Three fresh triplets (running, suspect off, control off) use unseen seeds. A pair passes when the running score exceeds the reference median by at least 5 dB, the suspect-off drop is at least 5 dB and the control changes by at most 3 dB. Attribution is *supported* with at least two passing pairs, a median drop of at least 5 dB and a survey gain of at least 4 dB. Otherwise it is *inconclusive*.

## Rail analyzer (simulated)

There are 4 trains and 4 sections, with 16 crossings per split. The splits are fit (two sets, 32 crossings), validation, survey and confirmation. Each crossing has speed, temperature and rain, and its response is energy in 2–5 kHz in dB. Injected cases are a wheel flat (periodic impacts for one train), a track defect (paired impacts at one section), a transient present only in the survey pass, and a clean case.

Ordinary least squares on intercept, speed, temperature, rain and section indicators is fitted on the fit split. It replaces the constant mean only if it has lower mean absolute error on validation. Residuals form a train by section grid. Candidates are rows and columns ranked by median residual, and the proposer chooses among the top three. A target passes a grid when at least 3 of its 4 cells reach 5 dB and at most one other cell does. The outcome is *supported* when both survey and confirmation grids pass, *nominal* when no residual reaches 5 dB in either, and otherwise *inconclusive*. Only the confirmation grid is independent of target selection.

## Limitations

- All thresholds (60%, 20%, 15%, 5 dB, 3 dB, 4 dB, 6 Hz) are fixed constants and have not been calibrated on independent data.
- Field exploration and confirmation come from the same clip and the same reference bank, so temporal correlation is not removed.
- A single channel cannot localize a component. A field verdict states a persistent deviation from the reference and does not diagnose a cause.
- Simulated experiments use the authors' own signal models, so recovery of injected faults demonstrates internal consistency only.
- Few real clips are used per asset, and no detection or false-alarm rates are claimed.
- Replay shows the verdict is reproducible from recorded PCM. It shares code with the original run and does not validate the plan itself.

