"""Shared helpers of the gate tests: the plan, REST calls and the onboarding."""

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
BASE = os.environ.get("BASE", "http://localhost:8123")
# read at import, so the tests can be parametrized over it; run.sh sets PLAN to the plan.json of assemble.py
PLAN: dict = json.loads(Path(os.environ["PLAN"]).read_text(encoding="utf-8"))
CLIENT_ID = f"{BASE}/"


def request(path: str, token: str | None = None, method: str = "GET", body=None) -> str:
    """Return the response text; raise RuntimeError for any HTTP or network failure.

    path: the path below BASE
    token: the access token, none for open endpoints
    method: the HTTP method
    body: a dict to send as JSON, or bytes
    """
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = body if isinstance(body, bytes) else (None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(
            urllib.request.Request(f"{BASE}{path}", data, headers, method=method),
            timeout=30,
        ) as response:
            return response.read().decode()
    except urllib.error.HTTPError as ex:
        raise RuntimeError(f"{path} {ex.code}") from ex
    except OSError as ex:
        raise RuntimeError(f"{path} {ex}") from ex


def api(token: str, path: str, method: str = "GET", body=None):
    """Return the parsed JSON response of an authenticated call.

    token: the access token
    path: the path below BASE
    method: the HTTP method
    body: a dict to send as JSON
    """
    return json.loads(request(path, token, method, body))


def post_state(token: str, item: dict) -> None:
    """Set the state of an entity.

    token: the access token
    item: a plan state with entity_id, state and attributes
    """
    api(
        token,
        f"/api/states/{item['entity_id']}",
        "POST",
        {"state": item["state"], "attributes": item["attributes"]},
    )


def state_of(token: str, entity: str) -> dict | None:
    """Return the state object of an entity, none when it does not exist.

    token: the access token
    entity: the entity ID
    """
    try:
        return api(token, f"/api/states/{entity}")
    except RuntimeError:
        return None


def onboard() -> str:
    """Create the CI user, finish the onboarding and return an access token."""
    users = {
        "client_id": CLIENT_ID,
        "name": "CI",
        "username": "ci",
        "password": "ci-pass-123",
        "language": "en",
    }
    code = json.loads(request("/api/onboarding/users", method="POST", body=users))["auth_code"]
    form = urllib.parse.urlencode({"grant_type": "authorization_code", "code": code, "client_id": CLIENT_ID}).encode()
    request_form = urllib.request.Request(f"{BASE}/auth/token", form, method="POST")
    with urllib.request.urlopen(request_form, timeout=30) as response:
        token = json.loads(response.read().decode())["access_token"]
    for step in ("core_config", "analytics", "integration"):
        body = {"client_id": CLIENT_ID, "redirect_uri": f"{CLIENT_ID}?auth_callback=1"} if step == "integration" else {}
        request(f"/api/onboarding/{step}", token, "POST", body)
    return token


def wait_for_state(token: str, entity: str, wanted, seconds: float = 15) -> dict | None:
    """Wait until the state object of an entity satisfies a test.

    token: the access token
    entity: the entity ID
    wanted: a function that takes the state object and returns whether to stop waiting
    seconds: how long to wait
    """
    end = time.monotonic() + seconds
    state = state_of(token, entity)
    while time.monotonic() < end and not (state and wanted(state)):
        time.sleep(0.5)
        state = state_of(token, entity)
    return state
