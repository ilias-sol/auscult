# Showing Auscult

Run `.\run.ps1` and open http://127.0.0.1:8000. The page plays a recorded run by itself and needs no network or model. The bar always says "Recorded run", so say it too.

To set your own pace, press Space to pause, then → or **Next** for each caption.

**Hook:** "Most AI demos ask you to trust the model. This agent has to earn it: first its twin must sound like the real room, then it has to survive an attempt to prove it wrong."

## What to say while it plays

| On screen | Say |
|---|---|
| Spec sheet | "This is all it gets. The sheet is wrong in ways we hid from it." |
| Refinement rounds | "Grok names a theory. Code tests it. If the error does not fall, the theory is thrown out." |
| Dashed line in the chart | "That line is the site compared with itself. No model can beat it, so that is where it stops." |
| Table of true values | "Now we open the answers." |
| Group tests | "Four pumps at almost the same speed sound alike. So it runs an experiment instead of guessing." |
| Locked plan | "The prediction is sealed before the test audio exists." |
| Speed test | "If it really is this pump, slowing it must move the line. It does." |
| Rejected copy | "One changed audio sample and the evidence is refused." |
| 26 weeks on watch | "It keeps listening through its own microphones. It follows drift, but never learns a fault as normal." |
| Week 15 | "The alarm hinted at Pump 2. The agent investigated by itself and found it was Pump 3." |

**One minute:** play from the refinement rounds, skip with →, and stop on the table of true values.

## Before you present

1. Run `.\run.ps1`, open the page and let it play once on the actual projector.
2. Keep the page loaded. Once the demo has started, it only needs the local server.
3. Turn off notifications. The demo has no sound, so you can talk over it.

## Hard questions

- **Why only pumps and fans?** They are the machines we have real recordings for. The same loop runs on simulated gearboxes, racks and rail in the repository.
- **Is this live?** No. It is one recorded run. The same code runs live in the lab.
- **What does Grok do?** It picks which theory to test and which machine to suspect. It never writes a verdict, and every proposal can be rejected.
- **Does it work on real machines?** Not shown. On real recordings the detector found 4 of 8 pump faults and 1 of 8 fan faults, with no false alarms on 16 healthy clips.
- **Isn't the twin easy, since you wrote the simulator?** Partly. It has the right kind of model and must find the hidden values. Missing physics would be harder, and then it should report that it is not confident.
- **Does the hash prove the result?** It proves the plan and audio were not changed afterwards. It is not a signature or a trusted timestamp.

Do not call the audio real, quote a detection rate beyond the table above, or say the agent controls physical equipment.
