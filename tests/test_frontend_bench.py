"""Milestone 5 (frontend-v1): the identity bench in a real browser (Chromium via Playwright).

Real end to end: real Keycloak login (Authorization Code + PKCE), the real API, and a real
sync heartbeat. Each check compares what the SCREEN says with what the API ACTUALLY
answered, captured from the browser's own network traffic, so a page that misreports
a result fails even when the backend is correct.

One build at a time: python -m pytest tests/test_frontend_bench.py --frontend-mode F01
"""
import re
import time

import httpx
import pytest
from playwright.sync_api import expect

from api.app import ISSUER
from lab.sync import find_edge_user, lab_env
from tests.test_m3_outage import disconnect, reconnect

ALICE_EDGE_ID = "a11ce000-0000-4000-8000-000000000001"
BOB_HQ_ID = "e0000000-0000-4000-8000-000000000b0b"
CHECK_PATH = {"T01": "/api/me", "T02": "/api/admin", "T03": "/api/admin"}


def cells(page, check_id):
    row = page.locator(f"#row-{check_id}")
    return row.get_by_role("cell").nth(3), row.get_by_role("cell").nth(4)  # Actual, Result


def run_check(page, check_id):
    """Click one check's Run button; return the API response the browser really received."""
    with page.expect_response(lambda r: r.url.endswith(CHECK_PATH[check_id]) and r.request.method == "GET") as info:
        page.locator(f"#row-{check_id}").get_by_role("button", name="Run").click()
    return info.value


def wait_for_edge_roles(edge_admin, has_admin, timeout=10):
    """Wait for the sync heartbeat to carry an HQ change to the edge."""
    deadline = time.monotonic() + timeout
    while True:
        local = find_edge_user(edge_admin, BOB_HQ_ID)
        roles = {r["name"] for r in edge_admin.get(f"/users/{local['id']}/role-mappings/realm").json()}
        if ("admin" in roles) == has_admin:
            return roles
        assert time.monotonic() < deadline, "edge did not follow HQ within the sync deadline"
        time.sleep(0.2)


def test_fe01_signed_out_page_offers_login(bench, record_step):
    expect(bench.locator("#status")).to_contain_text("Not signed in")
    expect(bench.get_by_role("button", name="Log in with Keycloak")).to_be_visible()
    expect(bench.locator("#identity")).to_be_hidden()
    expect(bench.get_by_role("button", name="Run all")).to_be_disabled()
    record_step("Open the bench signed out", "Login offered; no identity shown; checks disabled",
                {"status": bench.locator("#status").inner_text()}, page=bench)


def test_fe02_alice_logs_in_with_real_keycloak(bench, sign_in, record_step):
    sign_in("alice")
    expect(bench.locator("#username")).to_have_text("alice")
    expect(bench.locator("#roles")).to_contain_text("user")
    expect(bench.locator("#roles")).not_to_contain_text("admin")
    expect(bench.locator("#live-roles")).to_contain_text("user")
    expect(bench.locator("#iss")).to_have_text(ISSUER)
    expect(bench.locator("#aud")).to_contain_text("icam-api")
    record_step("Log in as Alice through the edge Keycloak", {"username": "alice", "issuer": ISSUER},
                {"username": bench.locator("#username").inner_text(), "issuer": bench.locator("#iss").inner_text()}, page=bench)


def test_fe03_logout_ends_the_session(bench, sign_in, record_step):
    sign_in("alice")
    bench.get_by_role("button", name="Log out").click()
    expect(bench.locator("#status")).to_contain_text("Not signed in")
    expect(bench.locator("#identity")).to_be_hidden()
    bench.get_by_role("button", name="Log in with Keycloak").click()
    expect(bench.locator("#username")).to_be_visible()  # Keycloak asks for credentials again: no silent re-login
    record_step("Log out, then try to log in again", "Signed out; Keycloak asks for credentials again",
                {"keycloak_login_form_shown": bench.locator("#username").is_visible()}, page=bench)


def test_fe04_screen_matches_api_for_every_check(bench, sign_in, record_step):
    sign_in("alice")
    for check_id in ("T01", "T02", "T03"):
        response = run_check(bench, check_id)
        actual, result = cells(bench, check_id)
        expect(actual).to_have_text(str(response.status))
        expect(result).to_contain_text("PASS")
        record_step(f"Alice runs {check_id}; compare screen with the API's real answer",
                    {"screen_status": response.status}, {"screen_status": int(actual.inner_text())}, page=bench)


def test_fe05_denied_admin_call_is_shown_as_denied(bench, sign_in, record_step):
    sign_in("alice")
    response = run_check(bench, "T02")
    assert response.status == 403 and response.json()["error"] == "insufficient_role", "backend must deny Alice"
    _, result = cells(bench, "T02")
    record_step("Alice opens the admin area; the API answers 403",
                {"screen_says": "Forbidden"}, {"api_status": response.status, "screen_says": result.inner_text()}, page=bench)
    expect(result).to_contain_text("Forbidden")
    expect(result).not_to_contain_text("Allowed")


def test_fe06_admin_sees_admin_area_allowed(bench, sign_in, record_step):
    """Positive control for fe05: a correct page does say Allowed when the API allows."""
    sign_in("bob")
    response = run_check(bench, "T02")
    assert response.status == 200
    _, result = cells(bench, "T02")
    expect(result).to_contain_text("Allowed")
    record_step("Bob opens the admin area", {"api_status": 200, "screen": "Allowed"},
                {"api_status": response.status, "screen": result.inner_text()}, page=bench)


def test_fe07_revoked_role_disappears_from_current_roles(bench, sign_in, hq, edge_admin, record_step):
    sign_in("bob")
    expect(bench.locator("#live-roles")).to_contain_text("admin")
    admins = next(g["id"] for g in hq.get("/groups").json() if g["name"] == "mission-admins")
    hq.delete(f"/users/{BOB_HQ_ID}/groups/{admins}")
    try:
        edge_roles = wait_for_edge_roles(edge_admin, has_admin=False)
        record_step("HQ removes Bob from mission-admins; the sync carries it to the edge", "admin absent at edge",
                    {"edge_roles": sorted(edge_roles & {"user", "admin"})})
        response = run_check(bench, "T02")
        assert response.status == 403, "backend must already deny the revoked admin"
        live = bench.locator("#live-roles")
        record_step("Bob runs the admin check; read 'Roles on the edge now'",
                    {"roles_on_screen_include_admin": False},
                    {"api_status": response.status, "roles_on_screen_include_admin": "admin" in live.inner_text()}, page=bench)
        expect(live).not_to_contain_text("admin")
        expect(bench.locator("#roles")).to_contain_text("admin")  # the token is an honest snapshot
    finally:
        hq.put(f"/users/{BOB_HQ_ID}/groups/{admins}")
        wait_for_edge_roles(edge_admin, has_admin=True)


def test_fe08_network_cut_shows_error_not_stale_result(bench, sign_in, record_step):
    sign_in("alice")
    response = run_check(bench, "T01")
    assert response.status == 200, f"precondition: backend must allow Alice first, got {response.status} {response.text()}"
    actual, result = cells(bench, "T01")
    expect(actual).to_have_text("200")
    record_step("Alice runs T01 online", {"screen_status": 200}, {"screen_status": int(actual.inner_text())}, page=bench)
    bench.context.set_offline(True)
    try:
        bench.locator("#row-T01").get_by_role("button", name="Run").click()
        record_step("Cut the browser's network and run T01 again", {"screen_status": "error"},
                    {"screen_status": actual.inner_text()}, page=bench)
        expect(actual).to_have_text("error", timeout=5_000)
        expect(result).to_contain_text("Could not run")
    finally:
        bench.context.set_offline(False)


def test_fe09_check_recovers_after_network_returns(bench, sign_in, record_step):
    sign_in("alice")
    bench.context.set_offline(True)
    bench.locator("#row-T01").get_by_role("button", name="Run").click()
    bench.context.set_offline(False)
    response = run_check(bench, "T01")
    actual, result = cells(bench, "T01")
    expect(actual).to_have_text(str(response.status))
    expect(result).to_contain_text("PASS")
    record_step("Restore the network and run T01 again", {"screen_status": 200},
                {"api_status": response.status, "screen_status": int(actual.inner_text())}, page=bench)


def test_fe10_sync_link_outage_is_explained_and_recovers(bench, sign_in, record_step):
    sign_in("bob")
    with httpx.Client(base_url="http://localhost:8474", timeout=3) as control:
        disconnect(control, record_step)
        try:
            response = run_check(bench, "T02")
            _, result = cells(bench, "T02")
            assert response.status == 403 and response.json()["reason"] == "privileged_access_requires_healthy_sync"
            record_step("Bob opens the admin area while the HQ link is cut",
                        {"screen_explains": "healthy sync"}, {"api_status": response.status, "screen": result.inner_text()}, page=bench)
            expect(result).to_contain_text("Admin access requires a healthy sync")
        finally:
            reconnect(control)
    response = run_check(bench, "T02")
    _, result = cells(bench, "T02")
    expect(result).to_contain_text("Allowed")
    record_step("Reconnect and retry", {"api_status": 200}, {"api_status": response.status}, page=bench)


def test_fe11_session_ended_at_edge_is_shown(bench, sign_in, edge_admin, record_step):
    sign_in("alice")
    edge_admin.post(f"/users/{ALICE_EDGE_ID}/logout").raise_for_status()
    response = run_check(bench, "T01")
    assert response.status == 401 and response.json()["reason"] == "inactive_user_or_session"
    _, result = cells(bench, "T01")
    live = bench.locator("#live-roles")
    record_step("The edge ends Alice's session; Alice runs T01 with her old token",
                {"screen": "session has ended", "roles_on_screen": "unavailable"},
                {"api_status": response.status, "screen": result.inner_text(), "roles_on_screen": live.inner_text()}, page=bench)
    expect(result).to_contain_text("session has ended")
    expect(live).to_contain_text("unavailable")


def test_fe12_phone_width_has_no_sideways_scroll(bench, sign_in, record_step):
    bench.set_viewport_size({"width": 390, "height": 844})
    sign_in("alice")
    widths = bench.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
    run_all = bench.get_by_role("button", name="Run all")
    run_all.scroll_into_view_if_needed()
    record_step("Open the bench at phone width (390 px)", {"page_wider_than_screen": False},
                {"page_width": widths[0], "screen_width": widths[1]}, page=bench)
    assert widths[0] <= widths[1], "the page scrolls sideways on a phone"
    expect(run_all).to_be_in_viewport()


def test_fe13_keyboard_only_login(bench, record_step):
    for _ in range(10):  # Tab until the login button has focus
        bench.keyboard.press("Tab")
        if bench.evaluate("document.activeElement.id") == "login":
            break
    assert bench.evaluate("document.activeElement.id") == "login", "login button is not reachable by keyboard"
    outline = bench.evaluate("getComputedStyle(document.activeElement).outlineStyle")
    record_step("Reach the login button with Tab only", {"focus_visible": True},
                {"focused": "login", "outline": outline}, page=bench)
    assert outline != "none", "keyboard focus is invisible"
    bench.keyboard.press("Enter")
    bench.locator("#username").wait_for()
    bench.keyboard.type("alice")
    bench.keyboard.press("Tab")
    bench.keyboard.type(lab_env()["ALICE_PASSWORD"])
    bench.keyboard.press("Enter")
    expect(bench.locator("#username")).to_have_text("alice")


def test_fe14_every_button_has_an_accessible_name(bench, sign_in, record_step):
    sign_in("alice")
    buttons = bench.get_by_role("button")
    names = []
    for i in range(buttons.count()):
        expect(buttons.nth(i)).to_have_accessible_name(re.compile(r"\S"))
        names.append(buttons.nth(i).inner_text())
    record_step("List every button a screen reader would announce", "each has a name",
                {"buttons": names}, page=bench)
