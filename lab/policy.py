"""Shared local sync status. No identity data, credentials, or tokens are stored here."""
import json
import math
import os
import tempfile
import time
from pathlib import Path

STATE_FILE = Path(__file__).resolve().parent.parent / "artifacts" / "sync-state.json"
FRESHNESS_SECONDS = 120
HEALTH_SECONDS = 2


def read_state(path=STATE_FILE):
    try:
        state = json.loads(path.read_text())
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def record_sync(success, path=STATE_FILE, clock=time.time):
    """Publish only a completed sync as fresh; replace the file atomically for API readers."""
    state = read_state(path)
    now = clock()
    state.update(healthy=success, checked_at=now)
    if success:
        state["last_success"] = now
    write_json(path, state)


def write_json(path, value):
    """Atomic JSON publication, with bounded retries for Windows readers holding the old file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as output:
            temporary = output.name
            json.dump(value, output, ensure_ascii=True)
        for attempt in range(10):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.01 * (attempt + 1))
    finally:
        if temporary and os.path.exists(temporary):
            os.unlink(temporary)


def access_error(role=None, path=STATE_FILE, clock=time.time):
    """Return (reason, HTTP status), or None when the documented offline policy permits access."""
    state = read_state(path)
    last_success = state.get("last_success")
    checked_at = state.get("checked_at")
    if any(type(value) not in (int, float) or not math.isfinite(value)
           for value in (last_success, checked_at)):
        return "sync_required", 503
    now = clock()
    # UTC epoch timestamps work across the separate sync/API processes; future dates fail closed.
    age = now - last_success
    check_age = now - checked_at
    if age < 0 or check_age < 0 or checked_at < last_success:
        return "sync_required", 503
    if age >= FRESHNESS_SECONDS:
        return "sync_freshness_expired", 403
    if role and (state.get("healthy") is not True or check_age >= HEALTH_SECONDS):
        return "privileged_access_requires_healthy_sync", 403
    return None
