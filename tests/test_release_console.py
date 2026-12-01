"""Unit controls for the gate, evidence boundary and local-only run API. No live lab needed."""
import json
import os
import copy
import re
import threading
import time
from html.parser import HTMLParser
import subprocess
import sys
from types import SimpleNamespace

import pytest

from api.app import create_app
from lab.catalog import EXPECTED_COUNT, REQUIRED
from lab.evidence import Evidence
from lab.gate import evaluate
from lab.runs import ROOT, RunStore, is_alive, read_report
from lab.demo_video import slides
from lab.policy import write_json


def complete_report():
    tests = {f"{node}[{index}]": {"outcome": "passed"}
             for node, case in REQUIRED.items() for index in range(case["count"])}
    return {"complete": True, "exit_code": 0, "collected": list(tests), "tests": tests}


@pytest.mark.parametrize("change,cleanup,expected", [
    ("none", True, "READY"), ("failed", True, "BLOCKED"), ("error", True, "INCONCLUSIVE"),
    ("skipped", True, "NOT READY"), ("missing", True, "NOT READY"),
    ("none", False, "INCONCLUSIVE"), ("interrupted", True, "INCONCLUSIVE"),
    ("collection_error", True, "INCONCLUSIVE"), ("unreported", True, "INCONCLUSIVE"),
    ("unknown_outcome", True, "INCONCLUSIVE"),
])
def test_gate_never_promotes_errors_skips_or_missing_checks(change, cleanup, expected):
    report = complete_report()
    first = next(iter(report["tests"]))
    if change in ("failed", "error", "skipped"):
        report["tests"][first]["outcome"] = change
        report["exit_code"] = 1 if change in ("failed", "error") else 0
    elif change == "missing":
        del report["tests"][first]
        report["collected"].remove(first)
    elif change == "interrupted":
        report["complete"] = False
    elif change == "collection_error":
        report["collection_errors"] = ["fixture import failed"]
    elif change == "unreported":
        del report["tests"][first]
    elif change == "unknown_outcome":
        report["tests"][first]["outcome"] = "unknown"
    result = evaluate(report, cleanup)
    assert result["gate"] == expected
    assert result["expected_count"] == EXPECTED_COUNT


def test_running_run_has_no_ready_verdict():
    assert evaluate(complete_report(), True, finished=False)["gate"] == "NOT READY"


def test_evidence_redacts_jwt_bearer_and_escaped_secrets(tmp_path):
    evidence = Evidence(tmp_path / "evidence.json")
    secret = 'private-"value\\with-escapes'
    evidence.secrets = [secret]
    evidence.report["detail"] = {"message": f'{secret} eyJheader.eyJpayload.signature Bearer opaque-token'}
    evidence.write()
    contents = evidence.path.read_text()
    assert "opaque-token" not in contents and "eyJheader" not in contents
    assert secret not in json.loads(contents)["detail"]["message"]
    assert "[REDACTED]" in contents


def test_evidence_redacts_basic_credentials_next_to_the_word_bearer(tmp_path):
    evidence = Evidence(tmp_path / "evidence.json")
    evidence.report["detail"] = "not a bearer token-Basic dGVzdDp0ZXN0"
    evidence.write()
    assert "dGVzdDp0ZXN0" not in evidence.path.read_text()


@pytest.fixture
def console(tmp_path, monkeypatch):
    store = RunStore(tmp_path / "runs")
    monkeypatch.setattr("lab.runs.source_metadata", lambda: {"revision": "unit-test-fixture", "source_digest": "fixture"})
    monkeypatch.setattr("lab.runs.subprocess.Popen", lambda *a, **k: SimpleNamespace(pid=123))
    return create_app(run_store=store).test_client(), store


def test_run_api_is_fixed_local_and_single_active(console):
    client, store = console
    assert client.get("/api/runs").json["runs"] == []
    headers = {"X-ICAM-Console": "1"}
    assert client.post("/api/runs", json={"mode": "baseline"}).status_code == 403
    assert client.post("/api/runs", json={"mode": "baseline"}, headers={**headers, "Origin": "https://evil.invalid"}).status_code == 403
    assert client.post("/api/runs", json={"mode": "D02"}, headers=headers).status_code == 400
    assert client.post("/api/runs", json={"mode": "baseline", "target": "http://evil.invalid"}, headers=headers).status_code == 400
    assert client.get("/api/runs", headers={"Host": "evil.invalid"}).status_code == 403
    assert client.get("/api/runs", environ_overrides={"REMOTE_ADDR": "192.0.2.10"}).status_code == 403
    response = client.post("/api/runs", json={"mode": "baseline"}, headers=headers)
    assert response.status_code == 202
    assert response.json["gate"] == "NOT READY" and response.json["tests"] == []
    run_id = response.json["id"]
    assert client.post("/api/runs", json={"mode": "D01"}, headers=headers).status_code == 409
    assert client.get(f"/api/runs/{run_id}/evidence").headers["Content-Disposition"].startswith("attachment;")
    assert client.get("/api/runs/not-a-run-id").status_code == 404
    with pytest.raises(KeyError):
        store.get("../secrets")


def test_saved_run_survives_new_store_instance(console):
    client, store = console
    run = client.post("/api/runs", json={"mode": "baseline"}, headers={"X-ICAM-Console": "1"}).json
    assert RunStore(store.root).get(run["id"])["mode"] == "baseline"


def test_malformed_evidence_cannot_produce_ready(tmp_path):
    path = tmp_path / "evidence.json"
    path.write_text('{"tests": []}')
    assert evaluate(read_report(path), True)["gate"] == "INCONCLUSIVE"


def test_timeout_is_inconclusive_attempts_cleanup_and_releases_slot(console, monkeypatch):
    client, store = console
    run = client.post("/api/runs", json={"mode": "baseline"}, headers={"X-ICAM-Console": "1"}).json
    calls = []
    monkeypatch.setattr("lab.runs.reset_process", lambda: calls.append("reset"))

    def timeout(**kwargs):
        raise subprocess.TimeoutExpired("pytest", 240)

    process = SimpleNamespace(pid=123, communicate=timeout, poll=lambda: None)
    monkeypatch.setattr("lab.runs.subprocess.Popen", lambda *a, **k: process)
    monkeypatch.setattr("lab.runs.stop_tree", lambda p: calls.append("stop"))
    result = store.execute(run["id"])
    assert result["gate"] == "INCONCLUSIVE" and result["status"] == "error"
    assert result["cleanup_verified"] is True and result["lab_locked"] is False
    assert calls == ["reset", "stop", "reset"]


def test_preflight_error_is_saved_and_never_ready(console, monkeypatch):
    client, store = console
    run = client.post("/api/runs", json={"mode": "baseline"}, headers={"X-ICAM-Console": "1"}).json

    def unavailable():
        raise subprocess.CalledProcessError(1, "lab.reset")

    monkeypatch.setattr("lab.runs.reset_process", unavailable)
    result = store.execute(run["id"])
    assert result["gate"] == "INCONCLUSIVE" and result["cleanup_verified"] is False
    assert result["counts"]["passed"] == 0


def test_unstopped_process_retains_lab_lock(console, monkeypatch):
    client, store = console
    run = client.post("/api/runs", json={"mode": "baseline"}, headers={"X-ICAM-Console": "1"}).json
    monkeypatch.setattr("lab.runs.reset_process", lambda: None)
    monkeypatch.setattr("lab.runs.subprocess.Popen", lambda *a, **k: SimpleNamespace(pid=123, communicate=lambda **k: (b"", None), returncode=1, poll=lambda: None))

    def cannot_stop(process):
        raise OSError("unit fixture: process is still alive")

    monkeypatch.setattr("lab.runs.stop_tree", cannot_stop)
    result = store.execute(run["id"])
    assert result["gate"] == "INCONCLUSIVE" and result["lab_locked"] is True
    assert client.post("/api/runs", json={"mode": "D01"}, headers={"X-ICAM-Console": "1"}).status_code == 409


def test_abandoned_run_recovery_never_promotes_it_to_ready(console, monkeypatch):
    client, store = console
    run = client.post("/api/runs", json={"mode": "baseline"}, headers={"X-ICAM-Console": "1"}).json
    run.update(deadline=0, worker_pid=123, pytest_pid=456)
    store.save(run, True)
    expired = store.get(run["id"])
    assert expired["status"] == "error" and expired["gate"] == "INCONCLUSIVE" and expired["lab_locked"]
    monkeypatch.setattr("lab.runs.is_alive", lambda pid: True)
    with pytest.raises(RuntimeError, match="still alive"):
        store.recover()
    monkeypatch.setattr("lab.runs.is_alive", lambda pid: False)
    monkeypatch.setattr("lab.runs.reset_process", lambda: None)
    recovered = store.recover()
    assert recovered["gate"] == "INCONCLUSIVE" and not recovered["lab_locked"]
    assert client.post("/api/runs", json={"mode": "D01"}, headers={"X-ICAM-Console": "1"}).status_code == 202


def test_source_change_during_execution_prevents_ready(console, monkeypatch):
    client, store = console
    run = client.post("/api/runs", json={"mode": "baseline"}, headers={"X-ICAM-Console": "1"}).json
    monkeypatch.setattr("lab.runs.reset_process", lambda: None)
    report_path = store.root / run["id"] / "evidence.json"
    report_path.parent.mkdir(parents=True)
    report_path.write_text(json.dumps(complete_report()))
    monkeypatch.setattr("lab.runs.subprocess.Popen", lambda *a, **k: SimpleNamespace(pid=123, communicate=lambda **k: (b"Bearer opaque-diagnostic-token", None), returncode=0, poll=lambda: 0))
    monkeypatch.setattr("lab.runs.source_metadata", lambda: {"source_digest": "changed-during-unit-test"})
    result = store.execute(run["id"])
    assert result["gate"] == "INCONCLUSIVE" and result["cleanup_verified"] is True
    assert "Source files changed" in result["error"]
    assert "opaque-diagnostic-token" not in result["runner_output"]


def test_pytest_plugin_reports_real_phase_error_and_pass(tmp_path):
    source = tmp_path / "test_sample.py"
    source.write_text('import pytest\n@pytest.fixture\ndef broken():\n    raise RuntimeError("lab unavailable")\ndef test_pass():\n    assert 2 + 2 == 4\ndef test_error(broken):\n    pass\n')
    report_path = tmp_path / "evidence.json"
    result = subprocess.run([sys.executable, "-m", "pytest", str(source), "-q", "-p", "lab.evidence",
                             "--evidence-file", str(report_path)], cwd=ROOT, capture_output=True, timeout=20)
    assert result.returncode == 1
    report = read_report(report_path)
    assert report["complete"] is True
    outcomes = {c["outcome"] for c in report["tests"].values()}
    assert outcomes == {"passed", "error"}


def test_process_liveness_probe_does_not_signal_processes():
    assert is_alive(os.getpid()) is True
    child = subprocess.Popen([sys.executable, "-c", "pass"])
    child.wait(timeout=5)
    assert is_alive(child.pid) is False


def test_console_assets_and_script_ids_are_served(console):
    client, store = console
    response = client.get("/console")
    assert response.status_code == 200

    class Elements(HTMLParser):
        def __init__(self):
            super().__init__()
            self.ids = []
        def handle_starttag(self, tag, attrs):
            attributes = dict(attrs)
            if "id" in attributes:
                self.ids.append(attributes["id"])

    page = Elements()
    page.feed(response.text)
    assert len(page.ids) == len(set(page.ids)), "duplicate DOM IDs"
    script = client.get("/static/console.js")
    assert script.status_code == 200
    assert set(re.findall(r'\$\("([^"]+)"\)', script.text)) <= set(page.ids)
    assert client.get("/static/console.css").status_code == 200


@pytest.mark.parametrize("change", [None, "source", "cleanup", "observation", "gate"])
def test_demo_uses_matching_verdicts_and_actual_t08_observations(change):
    baseline = {"id": "unit-baseline", "mode": "baseline", "gate": "READY", "source_digest": "unit-source",
                "policy_digest": "unit-policy", "suite": "release-v1", "cleanup_verified": True,
                "expected_count": 52, "elapsed_seconds": 100,
                "counts": {"passed": 52, "failed": 0, "error": 0, "skipped": 0},
                "tests": [{"nodeid": "test_t08_revocation_during_outage_denies_old_admin_token", "steps": [{
                    "action": "Reconnect, reconcile, then use the old admin token",
                    "actual": {"status": 403, "token_unexpired": True, "recovery_seconds": 2,
                               "body": {"error": "insufficient_role"}},
                }]}]}
    faulty = copy.deepcopy(baseline)
    faulty.update(id="unit-D01", mode="D01", gate="BLOCKED", counts={"passed": 51, "failed": 1, "error": 0, "skipped": 0})
    faulty["tests"][0]["steps"][0]["actual"]["status"] = 200
    if change == "source":
        faulty["source_digest"] = "different-unit-source"
    elif change == "cleanup":
        faulty["cleanup_verified"] = False
    elif change == "observation":
        faulty["tests"][0]["steps"][0]["actual"]["status"] = 403
    elif change == "gate":
        faulty["gate"] = "READY"
    if change:
        with pytest.raises(ValueError):
            slides(baseline, faulty)
    else:
        result = slides(baseline, faulty)
        assert len(result) == 6 and "200" in " ".join(result[4][1])


def test_atomic_publication_retries_short_permission_errors_and_raises_when_exhausted(tmp_path, monkeypatch):
    path = tmp_path / "state.json"
    write_json(path, {"version": 1})
    original = os.replace
    attempts = []

    def briefly_locked(source, target):
        attempts.append(1)
        if len(attempts) <= 3:
            raise PermissionError("unit fixture: old snapshot still open")
        original(source, target)

    monkeypatch.setattr("lab.policy.os.replace", briefly_locked)
    monkeypatch.setattr("lab.policy.time.sleep", lambda seconds: None)
    write_json(path, {"version": 2})
    assert len(attempts) == 4 and json.loads(path.read_text()) == {"version": 2}
    attempts.clear()

    def locked(source, target):
        attempts.append(1)
        raise PermissionError("unit fixture: file stays locked")

    monkeypatch.setattr("lab.policy.os.replace", locked)
    with pytest.raises(PermissionError):
        write_json(path, {"version": 3})
    assert len(attempts) == 10
    assert json.loads(path.read_text()) == {"version": 2}
    assert list(tmp_path.iterdir()) == [path], "failed publication must remove its temporary file"


def test_atomic_snapshot_can_be_replaced_while_a_short_reader_finishes(tmp_path):
    path = tmp_path / "state.json"
    write_json(path, {"version": 1})
    opened = threading.Event()
    observed = []

    def reader():
        with path.open() as stream:
            opened.set()
            time.sleep(0.06)
            observed.append(json.load(stream))

    thread = threading.Thread(target=reader)
    thread.start()
    try:
        assert opened.wait(timeout=2)
        write_json(path, {"version": 2})
    finally:
        thread.join(timeout=2)
    assert not thread.is_alive()
    assert observed == [{"version": 1}]
    assert json.loads(path.read_text()) == {"version": 2}
