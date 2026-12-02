"""Shared lab fixtures: wait for the edge Keycloak, log people in, and build the API.

Login uses the real OIDC Authorization Code + PKCE flow against the EDGE Keycloak.
The test plays both the browser (fills in Keycloak's login form) and the client
app (swaps the one-time code + PKCE secret for tokens).
"""
import base64
import hashlib
import html
import re
import secrets
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from werkzeug.serving import make_server

from api.app import ISSUER, create_app
from lab.frontend_faults import FRONTEND_MODES
from lab.policy import read_state
from lab.runs import RunStore
from lab.sync import EDGE_URL, ENTERPRISE_SYNC_URL, ENTERPRISE_URL, admin_client, lab_env, sync
from lab.evidence import utc_now

CLIENT_ID = "icam-web"
REDIRECT_URI = "http://localhost:5000/"


def wait_for_keycloak(issuer, expected_issuer=None):
    """Wait (bounded: 90 s) for a Keycloak realm; return its OIDC discovery document."""
    deadline = time.monotonic() + 90
    while True:
        try:
            response = httpx.get(f"{issuer}/.well-known/openid-configuration", timeout=3)
            if response.status_code == 200:
                config = response.json()
                expected = expected_issuer or issuer
                assert config["issuer"] == expected, f"Keycloak reports issuer {config['issuer']}, expected {expected}"
                return config
        except httpx.TransportError:
            pass
        if time.monotonic() > deadline:
            raise RuntimeError(f"Keycloak not reachable at {issuer} after 90 s. Run: docker compose up -d")
        time.sleep(2)


@pytest.fixture(scope="session")
def oidc():
    return wait_for_keycloak(ISSUER)  # the edge


@pytest.fixture(scope="session")
def enterprise_ready():
    config = wait_for_keycloak(f"{ENTERPRISE_URL}/realms/enterprise")
    wait_for_keycloak(f"{ENTERPRISE_SYNC_URL}/realms/enterprise", expected_issuer=config["issuer"])
    return config


@pytest.fixture
def hq(oidc, enterprise_ready):
    with admin_client(ENTERPRISE_URL, "enterprise", "qa-harness", lab_env()["QA_HARNESS_SECRET"]) as client:
        yield client


@pytest.fixture
def edge_admin(oidc):
    with admin_client(EDGE_URL, "edge", "edge-sync", lab_env()["EDGE_SYNC_SECRET"]) as client:
        yield client


def submit_login(oidc, username, password, browser, pkce_challenge, state):
    """Open Keycloak's login page and submit the form. Returns Keycloak's response."""
    login_page = browser.get(
        oidc["authorization_endpoint"],
        params={
            "client_id": CLIENT_ID,
            "response_type": "code",
            "scope": "openid",
            "redirect_uri": REDIRECT_URI,
            "state": state,
            "code_challenge": pkce_challenge,
            "code_challenge_method": "S256",
        },
    )
    login_page.raise_for_status()
    # Keycloak marks its login cookies "Secure". Browsers still send those to http://localhost
    # (localhost counts as a secure context); Python's cookie jar doesn't, so apply the browser rule.
    for cookie in browser.cookies.jar:
        cookie.secure = False
    # ponytail: reads Keycloak 26.8.2's default login form; switch to Playwright if the theme changes.
    form = re.search(r'<form[^>]*id="kc-form-login"[^>]*>', login_page.text)
    assert form, "Keycloak login form not found"
    action = html.unescape(re.search(r'action="([^"]+)"', form.group(0)).group(1))
    return browser.post(action, data={"username": username, "password": password})


@pytest.fixture(scope="session")
def login(oidc):
    """Returns login(username) -> Keycloak token response, or None if Keycloak refuses the login."""

    def do_login(username, password=None):
        if password is None:
            password = lab_env()[f"{username.upper()}_PASSWORD"]
        verifier = secrets.token_urlsafe(64)  # the PKCE secret; stays here until the code swap
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        state = secrets.token_urlsafe(16)
        with httpx.Client(timeout=10) as browser:  # keeps Keycloak's login cookies, like a browser
            submitted = submit_login(oidc, username, password, browser, challenge, state)
            if submitted.status_code != 302:
                return None  # Keycloak showed the login page again (wrong password, disabled account...)
            redirect = parse_qs(urlparse(submitted.headers["location"]).query)
            assert redirect["state"] == [state], "state mismatch: response wasn't for our login request"
            tokens = browser.post(
                oidc["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "client_id": CLIENT_ID,
                    "code": redirect["code"][0],
                    "redirect_uri": REDIRECT_URI,
                    "code_verifier": verifier,
                },
            )
            tokens.raise_for_status()
            return tokens.json()

    return do_login


@pytest.fixture
def api(oidc, enterprise_ready):
    sync()
    return create_app().test_client()  # real key source (edge JWKS) and real live check (edge userinfo)


def pytest_addoption(parser):
    parser.addoption("--sync-mode", choices=("baseline", "D01"), default="baseline",
                     help="reference sync mode for M3 only; D01 should fail the T08 assertion")
    parser.addoption("--frontend-mode", choices=FRONTEND_MODES, default="baseline",
                     help="bench page build served to the frontend suite; F01-F03 are seeded faults")


def evidence_dir(config):
    """Screenshots live next to the run's evidence.json; plain pytest runs use artifacts/screenshots."""
    evidence_file = config.getoption("--evidence-file", default=None)
    return Path(evidence_file).parent if evidence_file else Path(__file__).resolve().parent.parent / "artifacts" / "screenshots"


@pytest.fixture
def record_step(request):
    steps = []
    request.node.user_properties.append(("evidence", steps))

    def record(action, expected, actual, page=None):
        step = {"at": utc_now(), "action": action, "expected": expected, "actual": actual}
        if page is not None:  # a real browser screenshot of this exact moment
            name = f"{re.sub(r'[^A-Za-z0-9]+', '-', request.node.name).strip('-')}-{len(steps) + 1}.png"
            path = evidence_dir(request.config) / "screenshots" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=path)
            step["screenshot"] = f"screenshots/{name}"
        steps.append(step)

    return record


# --- Milestone 5: the bench page under test, served on its own port (5001) ---

class NoRuns(RunStore):
    """The app under test must never start a factory run (that would recurse into the lab)."""

    def start(self, mode):
        raise RuntimeError("Runs are disabled in the app under test.")


@pytest.fixture(scope="module")
def bench_server(oidc, enterprise_ready, request, tmp_path_factory):
    """Real Flask app on localhost:5001 serving the chosen bench build, with a live sync heartbeat.

    Module scope: the heartbeat must not run during backend files that drive the sync themselves.
    """
    assert sync() == [], "lab must start at the enterprise baseline"
    started = time.time()
    worker = subprocess.Popen([sys.executable, "-m", "lab.sync", "--watch"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    app = create_app(run_store=NoRuns(tmp_path_factory.mktemp("no-runs")),
                     frontend_mode=request.config.getoption("--frontend-mode"))
    server = make_server("127.0.0.1", 5001, app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while read_state().get("last_success", 0) <= started:
            assert time.monotonic() < deadline, "sync heartbeat did not start within 15 s"
            time.sleep(0.1)
        yield "http://localhost:5001"
    finally:
        server.shutdown()
        thread.join(timeout=5)
        worker.terminate()
        try:
            worker.wait(timeout=5)
        except subprocess.TimeoutExpired:
            worker.kill()
            worker.wait(timeout=5)
        httpx.post("http://localhost:8474/reset", timeout=3).raise_for_status()
        sync()
        assert sync() == [], "cleanup must leave edge and HQ in sync"


@pytest.fixture
def browser_context_args(browser_context_args):
    return {**browser_context_args, "viewport": {"width": 1280, "height": 900}}


@pytest.fixture
def bench(page, bench_server):
    """One isolated browser context per test, with bounded waits."""
    page.set_default_timeout(10_000)
    page.goto(bench_server)
    return page


@pytest.fixture
def sign_in(bench):
    """sign_in(username): real Authorization Code + PKCE login through the edge Keycloak's own page."""

    def do_sign_in(username):
        bench.get_by_role("button", name="Log in with Keycloak").click()
        bench.locator("#username").fill(username)
        bench.locator("#password").fill(lab_env()[f"{username.upper()}_PASSWORD"])
        bench.locator("#kc-login").click()
        bench.get_by_text("Signed in.").wait_for()

    return do_sign_in
