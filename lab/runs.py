"""One local release run at a time, using standard-library processes and SQLite history."""
import argparse
import hashlib
import json
import os
import re
import signal
import sqlite3
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

from lab.catalog import CATALOG, REQUIRED
from lab.evidence import sanitize, utc_now
from lab.gate import evaluate
from lab.sync import lab_env

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "artifacts" / "runs"
RUN_TIMEOUT = 240


def read_report(path):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict) or not isinstance(value.get("tests", {}), dict):
            return {"collection_errors": ["Invalid evidence schema"]}
        if any(not isinstance(case, dict) for case in value.get("tests", {}).values()):
            return {"collection_errors": ["Invalid evidence schema"]}
        return value
    except (OSError, ValueError):
        return {}


def source_metadata():
    revision = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True,
                              text=True, timeout=5, check=True).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True,
                           text=True, timeout=5, check=True).stdout.strip() != ""
    digest = hashlib.sha256()
    paths = [ROOT / name for name in ("compose.yaml", "requirements.txt", "pytest.ini")]
    for directory in ("api", "lab", "tests"):
        paths += [p for p in (ROOT / directory).rglob("*") if p.suffix in (".py", ".json", ".html", ".js", ".css")]
    for path in sorted(paths):
        digest.update(path.relative_to(ROOT).as_posix().encode())
        digest.update(path.read_bytes())
    return {"revision": revision, "working_tree_dirty": dirty, "source_digest": digest.hexdigest(),
            "policy_digest": hashlib.sha256((ROOT / "lab/policy.py").read_bytes()).hexdigest()}


def child_environment():
    env = os.environ.copy()
    for key in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "ICAM_ISSUER", "ICAM_AUDIENCE", "ICAM_JWKS_URL", "ICAM_USERINFO_URL"):
        env.pop(key, None)
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    return env


def stop_tree(process):
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True, timeout=10, check=True)
    else:
        os.killpg(process.pid, signal.SIGKILL)
    process.wait(timeout=10)


def reset_process():
    subprocess.run([sys.executable, "-m", "lab.reset"], cwd=ROOT, env=child_environment(),
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=45, check=True)


def is_alive(pid):
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return ctypes.get_last_error() == 5  # access denied cannot establish that it stopped
        try:
            code = wintypes.DWORD()
            if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == 259
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


class RunStore:
    def __init__(self, root=RUNS_DIR):
        self.root = Path(root).resolve()

    @contextmanager
    def db(self):
        self.root.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.root / "runs.sqlite", timeout=5)
        try:
            connection.execute("CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, active INTEGER, record TEXT NOT NULL)")
            connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS one_active_run ON runs(active) WHERE active=1")
            with connection:
                yield connection
        finally:
            connection.close()

    def save(self, record, active):
        with self.db() as db:
            db.execute("UPDATE runs SET active=?, record=? WHERE id=?", (int(active), json.dumps(record), record["id"]))

    def get(self, run_id):
        if not re.fullmatch(r"[0-9a-f]{32}", run_id):
            raise KeyError(run_id)
        with self.db() as db:
            row = db.execute("SELECT record FROM runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            raise KeyError(run_id)
        record = json.loads(row[0])
        report = read_report(self.root / run_id / "evidence.json")
        finished = record["status"] not in ("queued", "running")
        error = record.get("error")
        if not finished and time.time() > record["deadline"]:
            error = "Worker did not finalize within its deadline. Lab lock retained; inspect the local worker before recovery."
            record.update(status="error", phase="Worker deadline exceeded", lab_locked=True, cleanup_verified=False,
                          elapsed_seconds=round(time.time() - record["deadline"] + 360, 3))
            finished = True
        decision = evaluate(report, record.get("cleanup_verified"), finished=finished,
                            runner_error=error, required=record["required"])
        return {**record, **decision, "tests": list(report.get("tests", {}).values()),
                "collection_errors": report.get("collection_errors", []), "recorded": finished}

    def history(self):
        with self.db() as db:
            ids = [row[0] for row in db.execute("SELECT id FROM runs ORDER BY rowid DESC LIMIT 30")]
        return [{k: v for k, v in self.get(run_id).items() if k not in ("tests", "required", "collection_errors")}
                for run_id in ids]

    def recover(self):
        with self.db() as db:
            row = db.execute("SELECT id FROM runs WHERE active=1").fetchone()
        if row is None:
            raise RuntimeError("No abandoned run owns the lab.")
        record = self.get(row[0])
        if record["status"] != "error" or not record.get("lab_locked"):
            raise RuntimeError("The active run has not exceeded its deadline or failed to stop.")
        if any(is_alive(record[key]) for key in ("worker_pid", "pytest_pid") if record.get(key)):
            raise RuntimeError("A recorded worker is still alive. Recovery will not interrupt it.")
        reset_process()
        record.update(status="error", phase="Abandoned run recovered", finished_at=utc_now(),
                      cleanup_verified=True, lab_locked=False, error="Abandoned execution; cleanup recovered after workers stopped.")
        self.save(record, False)
        return self.get(record["id"])

    def start(self, mode):
        if mode not in ("baseline", "D01"):
            raise ValueError("mode must be baseline or D01")
        run_id = uuid.uuid4().hex
        record = {"id": run_id, "mode": mode, "suite": "release-v1", "required": REQUIRED,
                  "network_profile": "Healthy, outage, 100ms latency, repeated recovery",
                  "policy": "lab-v1: freshness <120s; admin health <2s; recovery <=15s",
                  "created_at": utc_now(), "deadline": time.time() + 360,
                  "status": "queued", "phase": "Queued", "cleanup_verified": None,
                  "lab_locked": True, "python_version": sys.version.split()[0], "platform": sys.platform,
                  "reproduction": f".venv\\Scripts\\python.exe -m lab.runs --mode {mode}",
                  **source_metadata()}
        try:
            with self.db() as db:
                db.execute("INSERT INTO runs VALUES (?, 1, ?)", (run_id, json.dumps(record)))
        except sqlite3.IntegrityError:
            raise RuntimeError("A lab run is already active. Wait for its cleanup before starting another.") from None
        try:
            subprocess.Popen([sys.executable, "-m", "lab.runs", "--worker", run_id, "--root", str(self.root)],
                             cwd=ROOT, env=child_environment(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                             start_new_session=os.name != "nt")
        except OSError:
            record.update(status="error", phase="Worker could not start", error="Could not start the local worker.", lab_locked=False)
            self.save(record, False)
            raise RuntimeError("Could not start the local worker.") from None
        return self.get(run_id)

    def execute(self, run_id):
        record = self.get(run_id)
        # Only persisted metadata is kept in SQLite; per-case evidence remains in its run directory.
        record = {k: v for k, v in record.items() if k not in
                  ("tests", "collection_errors", "counts", "expected_count", "missing", "unexpected", "gate", "reason", "recorded")}
        started = time.monotonic()
        process = None
        output = None
        error = None
        cleanup = False
        lab_locked = False
        record.update(status="running", phase="Preparing synthetic baseline", started_at=utc_now(), worker_pid=os.getpid())
        self.save(record, True)
        try:
            reset_process()
            report_path = self.root / run_id / "evidence.json"
            command = [sys.executable, "-m", "pytest", *CATALOG, "-q", "--tb=short", "-p", "lab.evidence",
                       "--sync-mode", record["mode"], "--evidence-file", str(report_path)]
            process = subprocess.Popen(command, cwd=ROOT, env=child_environment(),
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                                       start_new_session=os.name != "nt")
            record.update(phase="Executing required assertions", pytest_pid=process.pid)
            self.save(record, True)
            output, _ = process.communicate(timeout=RUN_TIMEOUT)
            record["pytest_exit_code"] = process.returncode
        except subprocess.TimeoutExpired:
            error = "Run exceeded its bounded timeout. Required checks did not complete."
        except Exception as exc:
            error = f"Lab preparation or runner failed ({type(exc).__name__}). Start Docker Compose and stop manual watchers."
        finally:
            try:
                if process is not None:
                    stop_tree(process)
            except Exception as exc:
                lab_locked = process.poll() is None
                error = f"Could not stop pytest safely ({type(exc).__name__}); inspect the local worker."
            if process is not None and not lab_locked and output is None:
                try:
                    output, _ = process.communicate(timeout=10)
                except Exception:
                    error = error or "Could not collect final pytest diagnostics."
            if output:
                try:
                    settings = lab_env()
                    secrets = [v for k, v in settings.items() if "PASSWORD" in k or "SECRET" in k or "TOKEN" in k]
                    text = output.decode("utf-8", errors="replace") if isinstance(output, bytes) else output
                    record["runner_output"] = sanitize(text, secrets)[-12000:]
                except Exception:
                    record["runner_output"] = "Diagnostics omitted because redaction settings could not be read."
            try:
                if lab_locked:
                    raise RuntimeError("Pytest still owns the lab")
                record["phase"] = "Restoring proxy and verifying baseline cleanup"
                self.save(record, True)
                reset_process()
                cleanup = True
            except Exception as exc:
                error = f"Cleanup could not be verified ({type(exc).__name__}). Restore the local lab before retrying."
            try:
                record["finished_source_digest"] = source_metadata()["source_digest"]
                if record["finished_source_digest"] != record["source_digest"]:
                    error = "Source files changed during execution; rerun the unchanged release suite."
            except Exception:
                error = error or "Could not verify the source fingerprint after execution."
            report = read_report(self.root / run_id / "evidence.json")
            if report.get("exit_code") != record.get("pytest_exit_code") and process is not None:
                error = error or "Pytest exit code does not match its evidence."
            decision = evaluate(report, cleanup, runner_error=error, required=record["required"])
            status = {"READY": "passed", "BLOCKED": "failed", "INCONCLUSIVE": "error", "NOT READY": "incomplete"}[decision["gate"]]
            record.update(status=status, phase="Finished", finished_at=utc_now(),
                          elapsed_seconds=round(time.monotonic() - started, 3), cleanup_verified=cleanup, error=error,
                          lab_locked=lab_locked)
            self.save(record, lab_locked)
        return self.get(run_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("baseline", "D01"), default="baseline")
    parser.add_argument("--worker", help=argparse.SUPPRESS)
    parser.add_argument("--recover", action="store_true", help="recover an abandoned lab lock after its recorded workers have stopped")
    parser.add_argument("--root", type=Path, default=RUNS_DIR, help=argparse.SUPPRESS)
    args = parser.parse_args()
    store = RunStore(args.root)
    if args.recover:
        print(json.dumps(store.recover(), indent=2))
    elif args.worker:
        store.execute(args.worker)
    else:
        run = store.start(args.mode)
        print(f"Run {run['id']}: {args.mode}, fixed release-v1 suite", flush=True)
        while run["status"] in ("queued", "running"):
            time.sleep(1)
            run = store.get(run["id"])
        print(json.dumps({k: run[k] for k in ("id", "status", "gate", "reason", "counts", "cleanup_verified", "elapsed_seconds")}, indent=2))
        raise SystemExit(0 if run["gate"] == "READY" else 1)
