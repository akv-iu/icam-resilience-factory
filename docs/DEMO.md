# Milestone 4: reproduce and explain the release decision

Use the existing `.env` and virtual environment from README.md. This is an independent synthetic local lab. Run one release job at a time; stop manual sync watchers first. A run resets Alice/Bob and deletes only the reserved harness usernames matching `qa-[0-9a-f]{6}` in these lab realms.

## Run and inspect
```powershell
docker compose up -d
# Allow Keycloak to finish starting. This command succeeds when the lab is available:
.venv\Scripts\python.exe -m lab.reset
.venv\Scripts\python.exe api\app.py
```

Open http://localhost:5000/console. The original identity test bench remains at `/`. Choose baseline, start the fixed release-v1 suite and wait for cleanup. Then choose D01 and run the identical suite. The run button is disabled while the lab is owned by another run. Running a full suite includes the real token-expiry wait; do not promise a particular execution time.

Equivalent commands in a separate terminal (stop the UI's active run first by waiting for completion):
```powershell
.venv\Scripts\python.exe -m lab.runs --mode baseline
.venv\Scripts\python.exe -m lab.runs --mode D01
```
Baseline should exit 0 with READY. D01 should exit 1 with BLOCKED when T08 detects stale admin access. An unavailable lab produces INCONCLUSIVE, never READY. The fixed release-v1 contract contains the original 52 M1–M3 checks; runner/gate/redaction controls are tested separately by `python -m pytest tests/test_release_console.py tests/test_runner_cleanup.py -q`. `python -m pytest -q` runs all repository tests.

## Two-minute review
1. Select a saved READY baseline. Point out the **Recorded real run** label, measured counts and verified cleanup. Open metadata: revision, source hash, policy hash, UTC timestamps and reproduction command.
2. Inspect the matching baseline-versus-D01 comparison. The console requires matching source, policy and suite. Open D01 and filter to failures/errors.
3. Expand T08. Follow the admin positive control, verified link interruption, HQ group removal, then reconnection. Read actual 200 versus expected 403, the still-valid token flag and the measured recovery interval. The failing build remains BLOCKED.
4. Download the sanitized JSON. Its observed counts and case outcomes must agree with the UI. Show cleanup verification and explain that an ERROR would be INCONCLUSIVE.
5. Stop Docker Compose. Refresh a completed run: the recorded result remains available. Starting a new run with the lab down produces a new error, without changing the saved evidence of the earlier run.

## Captioned video
The video is an explicitly labeled evidence walkthrough generated from saved real runs; it is not a screen recording or a claim of a fresh live execution. It has burned-in captions and a separate SRT transcript, with no narration. FFmpeg/FFprobe must already be installed; no Python dependency is added.

```powershell
# Replace the two values with matching run IDs from your local console:
.venv\Scripts\python.exe -m lab.demo_video BASELINE_RUN_ID D01_RUN_ID
```
Outputs: `artifacts/demo/milestone-4.mp4` (90 seconds, 1280×720), `captions.srt`, and `demo.json` identifying the source runs and video hash. The generator refuses mismatched sources/policies/suites, an unverified cleanup, or T08 evidence that does not show baseline 403 and D01 200 with unexpired tokens.

## Failure and recovery behavior
Jobs use a 240-second pytest timeout plus bounded preparation/cleanup. The API accepts only `baseline` or `D01`, not commands, paths, URLs or proxy settings. Console routes require a loopback client and localhost Host; mutations also require JSON, a console header and a same-origin browser request. Keep Flask and every Compose port on loopback. This console is not a public runner service.

The worker is independent of Flask, so restarting the console does not cancel an active job. A hard-killed or stalled worker that cannot finalize retains the lab lock; its evidence is INCONCLUSIVE. After inspecting and stopping the recorded worker processes locally, recover with:
```powershell
.venv\Scripts\python.exe -m lab.runs --recover
```
Recovery refuses a live recorded worker, verifies a baseline reset before releasing the lock, and keeps the abandoned run INCONCLUSIVE. Automatic worker-crash recovery and a durable distributed queue are outside this milestone. Normal completion and timeout cleanup are bounded and tested.

End the API process with Ctrl+C, then `docker compose down`. Run records and the video live under git-ignored `artifacts/`; never commit `.env` or raw tokens. The SQLite history, sanitized per-run JSON and demo artifacts remain local. No remote deployment is part of this milestone.
