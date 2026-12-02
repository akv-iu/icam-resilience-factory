"""Milestone 5 (frontend-v1): the release console in a real browser.

Two kinds of check, labeled so nobody confuses them:
- REAL: the console talks to the real app under test (its run store is empty and can never start runs).
- MOCKED: Playwright answers /api/runs itself, to reach states that take minutes or a broken lab to
  produce for real (a run in progress, a lab that's unreachable, a recorded BLOCKED run).
  These test the console's rendering only; they say nothing about the backend.
"""
import json

import pytest
from playwright.sync_api import expect

RUN_ID = "0123456789abcdef0123456789abcdef"


@pytest.fixture
def console(page, bench_server):
    page.set_default_timeout(10_000)
    return page, f"{bench_server}/console"


def fake_run(status, gate, counts, tests=()):
    """A run record in the exact shape GET /api/runs/<id> returns (lab/runs.py RunStore.get)."""
    return {"id": RUN_ID, "mode": "D01", "suite": "release-v1", "status": status, "phase": "Finished" if status != "running" else "Executing required assertions",
            "gate": gate, "reason": "A required assertion failed; this reference build is not shippable." if gate == "BLOCKED" else "Run has not finished; no release decision yet.",
            "counts": {"passed": 0, "failed": 0, "error": 0, "skipped": 0, "running": 0, **counts}, "expected_count": 52,
            "created_at": "2026-12-01T03:12:08+00:00", "elapsed_seconds": 101.5, "cleanup_verified": status != "running" or None,
            "lab_locked": status == "running", "revision": "abc1234", "working_tree_dirty": False, "source_digest": "s", "policy": "lab-v1",
            "policy_digest": "p", "network_profile": "Healthy", "started_at": "2026-12-01T03:12:09+00:00", "reproduction": "python -m lab.runs --mode D01",
            "missing": [], "collection_errors": [], "error": None, "tests": list(tests)}


def mock_api(page, history, detail=None, start=None):
    def runs(route):
        if route.request.method == "POST" and start:
            route.fulfill(status=start[0], json=start[1])
        else:
            route.fulfill(json={"runs": history, "expected_count": 52})
    page.route("**/api/runs", runs)
    if detail:
        page.route(f"**/api/runs/{RUN_ID}", lambda route: route.fulfill(json=detail))


def test_fe15_console_empty_state_is_honest(console, record_step):
    """REAL: a console with no runs shows no verdict and no invented numbers."""
    page, url = console
    page.goto(url)
    expect(page.locator("#verdict")).to_have_text("No evidence yet")
    expect(page.locator("#history")).to_contain_text("No saved runs.")
    expect(page.locator("#passed")).to_have_text("—")
    expect(page.get_by_role("button", name="Run the checks")).to_be_enabled()
    record_step("Open the console with no saved runs", {"verdict": "No evidence yet"},
                {"verdict": page.locator("#verdict").inner_text()}, page=page)


def test_fe16_console_tablet_width_has_no_sideways_scroll(console, record_step):
    """REAL: tablet portrait width."""
    page, url = console
    page.set_viewport_size({"width": 820, "height": 1180})
    page.goto(url)
    page.locator("#verdict").wait_for()
    widths = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    record_step("Open the console at tablet width (820 px)", {"page_wider_than_screen": False},
                {"page_width": widths[0], "screen_width": widths[1]}, page=page)
    assert widths[0] <= widths[1], "the console scrolls sideways on a tablet"


def test_fe17_running_state_disables_start(console, record_step):
    """MOCKED: a run in progress must lock the start button and show no final verdict."""
    page, url = console
    running = fake_run("running", "NOT READY", {"passed": 10, "running": 1})
    mock_api(page, [running], detail=running)
    page.goto(url)
    start = page.locator("#start")
    expect(start).to_be_disabled()
    expect(start).to_contain_text("Running")
    expect(page.locator("#verdict")).to_have_text("NOT READY")
    record_step("Console while a run is in progress (mocked API)", {"start_enabled": False, "verdict": "NOT READY"},
                {"start_enabled": start.is_enabled(), "verdict": page.locator("#verdict").inner_text()}, page=page)


def test_fe18_start_conflict_is_reported(console, record_step):
    """MOCKED: the API refuses a second run; the console must say so, not pretend it started."""
    page, url = console
    mock_api(page, [], start=(409, {"error": "A lab run is already active. Wait for its cleanup before starting another."}))
    page.goto(url)
    page.get_by_role("button", name="Run the checks").click()
    expect(page.locator("#notice")).to_contain_text("already active")
    expect(page.locator("#verdict")).to_have_text("No evidence yet")
    record_step("Start a run while another is active (mocked 409)", {"notice_mentions": "already active"},
                {"notice": page.locator("#notice").inner_text()}, page=page)


def test_fe19_unreachable_lab_is_reported(console, record_step):
    """MOCKED: the run API is down; the console shows an error instead of stale or invented results."""
    page, url = console
    page.route("**/api/runs", lambda route: route.abort())
    page.goto(url)
    expect(page.locator("#notice")).to_contain_text("Could not load run evidence")
    expect(page.locator("#verdict")).to_have_text("No evidence yet")
    record_step("Open the console while the run API is unreachable (mocked)", {"notice_mentions": "Could not load"},
                {"notice": page.locator("#notice").inner_text()}, page=page)


def test_fe20_blocked_run_shows_the_failing_step(console, record_step):
    """MOCKED: a recorded BLOCKED run must show BLOCKED, the failed tile and the red step."""
    page, url = console
    failed = {"nodeid": "tests/test_m3_outage.py::test_t08_revocation_during_outage_denies_old_admin_token", "scenario": "T08",
              "requirements": ["R05"], "expected": "Old admin token gets 403", "duration": 9.2, "outcome": "failed", "output": "",
              "phases": {"setup": {"outcome": "passed", "duration": 1, "detail": ""},
                         "call": {"outcome": "failed", "duration": 8, "detail": "E   AssertionError: T08: revoked admin privilege survived reconnection"}},
              "steps": [{"at": "2026-12-01T03:13:00+00:00", "action": "Reconnect, reconcile, then use the old admin token",
                         "expected": {"status": 403}, "actual": {"status": 200}}]}
    blocked = fake_run("failed", "BLOCKED", {"passed": 51, "failed": 1}, tests=[failed])
    mock_api(page, [blocked], detail=blocked)
    page.goto(f"{url}#{RUN_ID}")
    expect(page.locator("#verdict")).to_have_text("BLOCKED")
    expect(page.locator("#failed")).to_have_text("1")
    page.locator("#scenario-map").get_by_role("button", name="T08").click()
    step = page.locator(".tl-item.bad").first
    expect(step).to_contain_text("Reconnect, reconcile, then use the old admin token")
    record_step("Open a recorded BLOCKED run and its T08 tile (mocked record)", {"verdict": "BLOCKED", "red_step_shown": True},
                {"verdict": page.locator("#verdict").inner_text(), "red_step_shown": step.is_visible()}, page=page)
