# Auscult build log · Vienna, 18 December 2026

All times are approximate local time. No credentials or raw CLI transcripts belong in this log.

- 14:55–15:35 · Previous session initialized the repository and Python environment. The acoustic simulator and DSP modules were present on handoff. Web and verification work had stopped before integration.
- 15:40 · Ran the simulator self-test and a three-seed bearing experiment. The mic 1 median peak prominence fell from 15.76 to 7.28 dB when the suspect was disabled. The control changed it to 15.70 dB. This was a targeted synthetic feasibility check.
- 15:50 · Started development. Checked remaining subscriptions, stopped an unresponsive Grok generation. Retested the Grok CLI with closed stdin. Reserved the general-purpose coding budget for integration and testing.
- 15:52 · Downloaded selected public DCASE WAVs by byte range and verified ZIP CRCs. Expanded the normal reference set to 42 clips for each machine after early tests showed strong between-recording variation. See recordings/README.md.
- 15:54–15:59 · Added independent checker, rail data generator, restricted model proposal adapters, run orchestration and in-memory evidence archive. Separated sample labels from scores and test plans. Initial local pilot localized each of the six simulated bearing injections and kept the clean and transient rack cases inconclusive. The initial real-audio detector flagged only two of four pump anomalies and zero of four fan anomalies. These exploratory cases are development data.
- 16:00–16:06 · Built interactive local Three.js models, audio playback, signal analysis, microphone and file ingestion, run history, blind reveal and replay. Ran an Edge browser pass over the four assets, the pump investigation, evidence replay, a blind rail run and a narrow layout.
- 16:07 · Design review. Pivoting from dark card styling to an instrument workbench. Next priorities are adaptable site-specific analysis and independent measurement of detector limits.
- 16:10 · Replaced the initial console with a light instrument workbench. Added a narrow-band screen, analyzer selection, leave-one-out calibration, waveform, spectrum and STFT views. The default pump 04 and fan 03 examples were selected from development clips to demonstrate a detectable change. They are not evaluation samples.
- 16:12–16:16 · Added site commissioning, including a bounded natural-language equipment list, 24 candidate sensor locations and exact minimum worst-distance search. The 3-mic example evaluates 2,024 arrangements. Unknown RPMs and geometry are simulated. Group isolation handles equal shaft rates. The simulation limit is 12 machines and 4 microphones.
- 16:17–16:21 · Added the site model, control policy, evidence plots, tests, spectrogram, evaluation script and supporting documentation. Grok drafted demo material. Several expensive CLI generations timed out. Direct CLI coding tools and scoped single-file proposals finished the remaining work. The app uses brief, tool-free JSON proposals. Grok hit the runtime timeout, which visibly fell back to the local path.
- 16:19–16:22 · A control fan masked the pump signal. Choosing a same-type peer and comparing distance before confirmation improved the seeded plant benchmark from 1/4 to 4/4. The same synthetic seeds were reused after this correction. Treat these numbers as regression checks. The checker threshold stayed fixed. See EVALUATION.md for the full local-planner run. The separate real-audio holdout was not used for this control change.
- 16:23 · All 20 unit tests passed. A headless Edge run at 1366×768, 1920×1080 and 390×844 exercised local planning, the pump, fan, rail and generated site, upload, run history, reveal, replay, tampering and ZIP download. Pump 3 was identified on three paired experiments. A separate command-line replay verified the exported 43-recording pump archive. Physical microphone capture was not tested. No external judge submission was made.
- After 16:23 · Added the speed challenge for supported rack and generated-site results. It locks a predicted frequency before recording three fresh pairs and controls, then reports supported, refuted or inconclusive. See CHALLENGE.md.
- After 16:23 · Added a printable evidence report beside the ZIP export. The supplied Grok draft was empty, so the renderer was written separately in backend/report.py. It escapes all receipt values, shows only selected fields and runs no scripts. Added tests/test_report.py and the browser check tests/smoke.cjs. The earlier count of 20 unit tests predates both features.

- 16:42–17:20 · Added the twin refinement loop, the 26-week lifecycle, the recorded autonomous demo, and reworked the page and documents. Grok 4.7 reviewed the project, drafted the demo plan and wrote web/story.js. Its 3D models were tried and dropped because they looked worse than the existing ones. Grok 4.7 planned every step of the recorded run (eight calls, no fallbacks, 75 s limit). An earlier attempt at the 18 s limit fell back to local rules and was discarded.
- 17:29–17:50 · Made Grok the only planner, with a 45 s limit. Replaced the pump and fan analyzer and scored the held-out clips once with it. Monitoring now uses the placed microphones and starts its own investigation. Reduced the page to pumps and fans.

## Demo recovery

Run the PowerShell launcher from the repository root and visit http://127.0.0.1:8000/?lab. If the hosted model stalls, choose Local rules only from the planner menu. The server stores up to twelve experiments in memory. Export the ZIP before restarting. Model calls are capped per server.

## Reproduction

Run the following from the root after setup.

~~~powershell
.\.venv\Scripts\python.exe -m backend.sim.selftest
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m pip install remotezip
.\.venv\Scripts\python.exe tools/fetch_audio.py
.\.venv\Scripts\python.exe -m backend.evaluate --holdout .agents/holdout --repeats 2 --output EVALUATION.md
.\.venv\Scripts\python.exe -m backend.receipt path-to-export.zip
.\.venv\Scripts\python.exe -m backend.challenge path-to-speed-export.zip
~~~

The browser check needs Microsoft Edge, Playwright in .agents/node_modules and the app running on port 8000. It saves .agents/challenge.png.

~~~powershell
$env:NODE_PATH=".agents/node_modules"
node tests/smoke.cjs
~~~

The site is served entirely from web/. It bundles Three.js r180, OrbitControls and RoomEnvironment, Lucide icons, Inter and IBM Plex Mono. License texts are in web/vendor. Dataset attribution and terms are in recordings/README.md. No raw transcripts, credentials, local environments or private uploads are part of the distribution.

## Team handoff · 16:36 Vienna

All 43 unit tests passed. The Edge smoke test passed, including pump identification, portable report download and mobile layout. To repeat from a Windows checkout with Node and Edge, run the launcher, then in a second PowerShell session run the following.

~~~powershell
npm install --prefix .agents --no-audit --no-fund playwright@1.66.1
$env:NODE_PATH=(Resolve-Path .agents/node_modules).Path
node tests/smoke.cjs
~~~

Team members can work independently on branches. Each computer needs its own local CLI login for hosted planning. Local rules require no login. Credentials, usage logs, local experiments, caches and raw uploads stay outside Git.
