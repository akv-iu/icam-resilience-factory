"""Exact policy boundaries without waiting 120 seconds or weakening JWT validation."""
import json

import httpx
import pytest

from lab.policy import access_error, read_state, record_sync
from lab.sync import sync


@pytest.mark.parametrize("age,role,expected", [
    (0, None, None),
    (119.999, None, None),
    (120, None, ("sync_freshness_expired", 403)),
    (120.001, None, ("sync_freshness_expired", 403)),
    (1.999, "admin", None),
    (2, "admin", ("privileged_access_requires_healthy_sync", 403)),
    (-0.001, None, ("sync_required", 503)),
], ids=["fresh sync", "119.999 s old", "exactly 120 s old", "120.001 s old",
        "admin, health 1.999 s", "admin, health exactly 2 s", "sync time in the future"])
def test_policy_boundaries(tmp_path, age, role, expected):
    path = tmp_path / "state.json"
    record_sync(True, path, clock=lambda: 1000)
    assert access_error(role, path, clock=lambda: 1000 + age) == expected


def test_failed_sync_preserves_freshness_but_denies_admin(tmp_path):
    path = tmp_path / "state.json"
    record_sync(True, path, clock=lambda: 1000)
    record_sync(False, path, clock=lambda: 1001)
    assert read_state(path) == {"healthy": False, "checked_at": 1001, "last_success": 1000}
    assert access_error(None, path, clock=lambda: 1001) is None
    assert access_error("admin", path, clock=lambda: 1001) == ("privileged_access_requires_healthy_sync", 403)
    assert access_error(None, path, clock=lambda: 1120) == ("sync_freshness_expired", 403)
    record_sync(True, path, clock=lambda: 1121)
    assert access_error("admin", path, clock=lambda: 1121) is None


@pytest.mark.parametrize("contents", [None, "broken JSON", "[]", "{}", json.dumps({
    "last_success": True, "checked_at": 1000, "healthy": True,
}), json.dumps({"last_success": float("nan"), "checked_at": 1000, "healthy": True})])
def test_missing_or_invalid_state_fails_closed(tmp_path, contents):
    path = tmp_path / "state.json"
    if contents is not None:
        path.write_text(contents)
    assert access_error(None, path, clock=lambda: 1000) == ("sync_required", 503)


def test_real_sync_error_does_not_advance_freshness(tmp_path):
    path = tmp_path / "state.json"
    record_sync(True, path, clock=lambda: 1000)

    def broken_hq(request):
        return httpx.Response(500)

    def untouched_edge(request):
        pytest.fail("HQ failure must stop this sync before any edge request")

    with httpx.Client(base_url="http://hq.invalid", transport=httpx.MockTransport(broken_hq),
                      event_hooks={"response": [lambda response: response.raise_for_status()]}) as hq:
        with httpx.Client(base_url="http://edge.invalid", transport=httpx.MockTransport(untouched_edge)) as edge:
            with pytest.raises(httpx.HTTPStatusError):
                sync(hq, edge, state_file=path)
    assert read_state(path)["last_success"] == 1000
    assert read_state(path)["healthy"] is False


def test_only_fixed_reference_modes_are_accepted(tmp_path):
    with pytest.raises(ValueError, match="Sync mode must be"):
        sync(mode="unrecognized", state_file=tmp_path / "state.json")
