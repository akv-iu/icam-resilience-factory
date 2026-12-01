"""Pytest's public reporting hooks produce sanitized, real per-phase evidence."""
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from lab.catalog import REQUIRED
from lab.sync import lab_env


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def sanitize(text, secrets=()):
    for secret in sorted(filter(None, secrets), key=len, reverse=True):
        text = text.replace(secret, "[REDACTED]")
    text = re.sub(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*", "[REDACTED JWT]", text)
    return re.sub(r"(?i)Bearer\s+[A-Za-z0-9_.-]+", "Bearer [REDACTED]", text)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            json.dump(value, output, ensure_ascii=True)
        os.replace(temporary, path)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()


def pytest_addoption(parser):
    parser.addoption("--evidence-file", help="sanitized JSON evidence output for the local runner")


def pytest_configure(config):
    if path := config.getoption("--evidence-file"):
        config.pluginmanager.register(Evidence(Path(path)))


class Evidence:
    def __init__(self, path):
        self.path = path
        settings = lab_env() if (Path(__file__).resolve().parent.parent / ".env").exists() else {}
        self.secrets = [v for k, v in settings.items() if "PASSWORD" in k or "SECRET" in k or "TOKEN" in k]
        self.report = {"complete": False, "collected": [], "tests": {}, "collection_errors": []}

    def write(self):
        self.report["updated_at"] = utc_now()
        def clean(value):
            if isinstance(value, str):
                return sanitize(value, self.secrets)
            if isinstance(value, dict):
                return {sanitize(k, self.secrets): clean(v) for k, v in value.items()}
            if isinstance(value, list):
                return [clean(v) for v in value]
            return value
        write_json(self.path, clean(self.report))

    def pytest_sessionstart(self, session):
        self.write()

    def pytest_collection_finish(self, session):
        self.report["collected"] = [item.nodeid for item in session.items]
        self.write()

    def pytest_collectreport(self, report):
        if report.failed:
            self.report["collection_errors"].append(str(report.longrepr))
            self.write()

    def pytest_runtest_logreport(self, report):
        base = report.nodeid.split("[", 1)[0]
        case = self.report["tests"].setdefault(report.nodeid, {
            "nodeid": report.nodeid, **REQUIRED.get(base, {}), "phases": {}, "steps": [],
        })
        case["phases"][report.when] = {
            "outcome": report.outcome, "duration": report.duration,
            "detail": str(report.longrepr)[:8000] if report.longrepr else "",
        }
        case["output"] = report.capstdout[-4000:]
        for name, value in report.user_properties:
            if name == "evidence":
                case["steps"] = value
        phases = case["phases"]
        if any(phases.get(stage, {}).get("outcome") == "failed" for stage in ("setup", "teardown")):
            case["outcome"] = "error"
        elif any(p["outcome"] == "skipped" for p in phases.values()):
            case["outcome"] = "skipped"
        elif phases.get("call", {}).get("outcome") == "failed":
            case["outcome"] = "failed"
        elif all(phases.get(stage, {}).get("outcome") == "passed" for stage in ("setup", "call", "teardown")):
            case["outcome"] = "passed"
        else:
            case["outcome"] = "running"
        case["duration"] = sum(p["duration"] for p in phases.values())
        self.write()

    def pytest_sessionfinish(self, session, exitstatus):
        self.report.update(complete=True, exit_code=int(exitstatus))
        self.write()
