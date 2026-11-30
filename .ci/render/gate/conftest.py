"""Fixtures of the gate tests: the onboarded token with the plan states posted, and driving states with a reset."""

import time

import pytest

from gate.common import PLAN, onboard, post_state

# the state of each entity after the token fixture posted the plan; the second pass wins, as it is posted last
QUIET = {item["entity_id"]: item for item in PLAN["states"] + PLAN["second_pass"]}


@pytest.fixture(scope="session")
def token() -> str:
    """Onboard the CI user, post the plan states and return the access token; exit 3 on failure, run.sh retries."""
    try:
        token = onboard()
        for item in PLAN["states"]:
            post_state(token, item)
        # Plotly needs two points with distinct times
        time.sleep(1.1)
        for item in PLAN["second_pass"]:
            post_state(token, item)
    except (RuntimeError, OSError) as ex:
        pytest.exit(f"infrastructure failure: {ex}", returncode=3)
    return token


@pytest.fixture
def drive(token: str):
    """Yield a function that sets the state of a plan entity, with no attributes; put the plan states back after the test.

    token: the access token
    """
    driven: list[str] = []

    def set_state(entity: str, state: str) -> None:
        driven.append(entity)
        post_state(token, {"entity_id": entity, "state": state, "attributes": {}})

    yield set_state
    for entity in dict.fromkeys(driven):
        post_state(token, QUIET[entity])
