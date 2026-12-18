# Auscult benchmark evaluation

Planner: local only, no network. Seed 0, 2 repeat(s) per synthetic case.
Each holdout file is run once because the field path is deterministic.

The fan and pump holdout clips have now been scored twice: once with the first analyzer and once, unchanged afterwards,
with the unsteadiness analyzer that was chosen on the development clips. Before: fan 0 of 8 and pump 4 of 8 faults, one false
alarm each. A third design should use new clips.

- **Supported true**: fault correctly flagged, with the right component where one exists.
- **False positives**: a clean, transient or normal case flagged as a fault.
- **Missed anomalies**: a real fault judged nominal.
- **Wrong component**: fault flagged but blamed on another component.
- **Inconclusive**: no decision; never counted as correct.
- **Precision** = supported true / all supported verdicts. **Abstention** = inconclusive / runs.
- **Sensitivity** = supported true / all faults, so abstentions and misses both count against it.

## rack

| Condition | Runs | Faults | Supported true | False positives | Missed anomalies | Correct normal | Inconclusive | Wrong component | Precision | Abstention | Sensitivity |
|---|---|---|---|---|---|---|---|---|---|---|---|
| bearing 1 · dry | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 2 · dry | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 3 · dry | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 4 · dry | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 5 · dry | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 6 · dry | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| transient · dry | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| clean · dry | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| bearing 1 · rain | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 2 · rain | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 3 · rain | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 4 · rain | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 5 · rain | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| bearing 6 · rain | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| transient · rain | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| clean · rain | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| **All** | 32 | 24 | 24 | 0 | 0 | 0 | 8 | 0 | 1.00 (24/24) | 0.25 (8/32) | 1.00 (24/24) |

Error attribution (false positives, misses, wrong component): none.

## rail

| Condition | Runs | Faults | Supported true | False positives | Missed anomalies | Correct normal | Inconclusive | Wrong component | Precision | Abstention | Sensitivity |
|---|---|---|---|---|---|---|---|---|---|---|---|
| track · dry | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| wheel · dry | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| transient · dry | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| clean · dry | 2 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | n/a | 0.00 (0/2) | n/a |
| track · rain | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| wheel · rain | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| transient · rain | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| clean · rain | 2 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | n/a | 0.00 (0/2) | n/a |
| **All** | 16 | 8 | 8 | 0 | 0 | 4 | 4 | 0 | 1.00 (8/8) | 0.25 (4/16) | 1.00 (8/8) |

Error attribution (false positives, misses, wrong component): none.

## plant

| Condition | Runs | Faults | Supported true | False positives | Missed anomalies | Correct normal | Inconclusive | Wrong component | Precision | Abstention | Sensitivity |
|---|---|---|---|---|---|---|---|---|---|---|---|
| bearing 3 (4 identical pumps) · dry | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| transient · dry | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| clean · dry | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| bearing 3 (4 identical pumps) · rain | 2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 | 1.00 (2/2) | 0.00 (0/2) | 1.00 (2/2) |
| transient · rain | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| clean · rain | 2 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | n/a | 1.00 (2/2) | n/a |
| **All** | 12 | 4 | 4 | 0 | 0 | 0 | 8 | 0 | 1.00 (4/4) | 0.67 (8/12) | 1.00 (4/4) |

Error attribution (false positives, misses, wrong component): none.

## fan (holdout)

| Condition | Runs | Faults | Supported true | False positives | Missed anomalies | Correct normal | Inconclusive | Wrong component | Precision | Abstention | Sensitivity |
|---|---|---|---|---|---|---|---|---|---|---|---|
| normal | 8 | 0 | 0 | 0 | 0 | 7 | 1 | 0 | n/a | 0.12 (1/8) | n/a |
| anomaly | 8 | 8 | 1 | 0 | 7 | 0 | 0 | 0 | 1.00 (1/1) | 0.00 (0/8) | 0.12 (1/8) |
| **All** | 16 | 8 | 1 | 0 | 7 | 7 | 1 | 0 | 1.00 (1/1) | 0.06 (1/16) | 0.12 (1/8) |

Error attribution (false positives, misses, wrong component): anomaly (7).

## pump (holdout)

| Condition | Runs | Faults | Supported true | False positives | Missed anomalies | Correct normal | Inconclusive | Wrong component | Precision | Abstention | Sensitivity |
|---|---|---|---|---|---|---|---|---|---|---|---|
| normal | 8 | 0 | 0 | 0 | 0 | 6 | 2 | 0 | n/a | 0.25 (2/8) | n/a |
| anomaly | 8 | 8 | 4 | 0 | 2 | 0 | 2 | 0 | 1.00 (4/4) | 0.25 (2/8) | 0.50 (4/8) |
| **All** | 16 | 8 | 4 | 0 | 2 | 6 | 4 | 0 | 1.00 (4/4) | 0.25 (4/16) | 0.50 (4/8) |

Error attribution (false positives, misses, wrong component): anomaly (2).

Runs that raised an error and were counted as inconclusive: 0.
