"""Nightly test of the gate: runs nightly.sh in the container; run.sh runs it last."""

import os
import subprocess

import pytest


def test_nightly_flow(token: str) -> None:
    """A changed tree is checked, swapped in and restarted, and the start clears restart_needed (nightly.sh asserts).

    token: the access token
    """
    prefix = os.environ.get("NIGHTLY_EXEC")
    if not prefix:
        pytest.skip("NIGHTLY_EXEC is not set")
    run = subprocess.run(
        [*prefix.split(), "bash", "/repo/.ci/render/nightly.sh"],
        env={**os.environ, "TOKEN": token},
        check=False,
    )
    assert run.returncode == 0, "nightly.sh failed, see its fail: line in the captured output"
