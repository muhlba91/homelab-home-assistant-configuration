#!/bin/bash
# Render gate: one Home Assistant container per channel runs the lifecycle steps, check_config and the boot, the pytest tests in gate/ check the dashboard.
# Usage: run.sh <stable|beta|dev> [pytest arguments, such as -k overview]; environment: SITE, STARTUP_TIMEOUT, HA_IMAGE, CHROME_PATH, PORT, SIZE_BUDGET_KB, SHOTS, GITHUB_TOKEN.
# Exit codes: 0 pass, 1 a check failed (never retried), 3 infrastructure failure (retried once).
set -euo pipefail

CHANNEL=${1:?usage: run.sh <stable|beta|dev> [pytest arguments]}
shift
# the rest goes to pytest; the expansion below stays safe for an empty array on the bash 3.2 of macOS
PYTEST_ARGS=("$@")
SITE=${SITE:-vie}
PORT=${PORT:-8123}
STARTUP_TIMEOUT=${STARTUP_TIMEOUT:-180}
WORK_PATH=/work
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_PATH=$(cd "${HERE}/../.." && pwd)
IMAGE=${HA_IMAGE:-ghcr.io/home-assistant/home-assistant:${CHANNEL}}
NAME="ha-ci-${CHANNEL}"
INFRA=3

case "${CHANNEL}" in
  stable | beta | dev) ;;
  *)
    echo "[ci] ERROR: unknown channel ${CHANNEL}" >&2
    exit 1
    ;;
esac

if command -v podman > /dev/null; then
  RUNTIME=podman
elif command -v docker > /dev/null; then
  RUNTIME=docker
else
  echo "[ci] ERROR: neither podman nor docker found" >&2
  exit 1
fi

INFO="${REPO_PATH}/build/render"
rm -rf "${INFO}"
mkdir -p "${INFO}"

#region functions
# shellcheck disable=SC2329 # invoked by the EXIT trap
function cleanup() {
  "${RUNTIME}" rm -f "${NAME}" > /dev/null 2>&1 || true
  rm -rf "${INFO}"
}

# Pull the image on a runner or when it is not present locally.
function pull_image() {
  if [[ -n "${CI:-}" ]] || ! "${RUNTIME}" image exists "${IMAGE}" 2> /dev/null; then
    echo "[ci] pulling ${IMAGE}"
    "${RUNTIME}" pull --quiet "${IMAGE}" > /dev/null || return "${INFRA}"
  fi
}

# One attempt; returns 0, 1 (check failed) or 3 (infrastructure).
function attempt() {
  local started
  local rc=0
  local env_args=(-e "SITE=${SITE}" -e "WORK_PATH=${WORK_PATH}")
  # the GitHub API limits unauthenticated calls per runner IP; a token from the workflow avoids that
  if [[ -n "${GITHUB_TOKEN:-}" ]]; then
    env_args+=(-e GITHUB_TOKEN)
  fi
  started=$(date +%s)
  if [[ -n "${SIZE_BUDGET_KB:-}" ]]; then
    env_args+=(-e "SIZE_BUDGET_KB=${SIZE_BUDGET_KB}")
  fi
  "${RUNTIME}" rm -f "${NAME}" > /dev/null 2>&1 || true
  pull_image || return $?

  "${RUNTIME}" run -d --name "${NAME}" -p "${PORT}:8123" -v "${REPO_PATH}:/repo:ro" \
    --entrypoint sleep "${IMAGE}" 86400 > /dev/null || return "${INFRA}"

  # the HA image has no bash and the steps need bsdtar and git, so this needs the network
  "${RUNTIME}" exec "${NAME}" apk add --no-cache bash libarchive-tools git > /dev/null || return "${INFRA}"
  "${RUNTIME}" exec "${env_args[@]}" "${NAME}" bash /repo/.ci/render/container.sh || rc=$?
  if [[ ${rc} -ne 0 ]]; then
    return "${rc}"
  fi
  echo "[ci] prepared after $(($(date +%s) - started)) s"

  "${RUNTIME}" cp "${NAME}:${WORK_PATH}/info/plan.json" "${INFO}/plan.json" || return 1
  "${RUNTIME}" exec -d "${NAME}" sh -c "set -a && . /repo/.ci/env && set +a && cd ${WORK_PATH}/ci && exec python3 -m homeassistant -c ${WORK_PATH}/ci > ${WORK_PATH}/ha.log 2>&1" \
    || return "${INFRA}"
  wait_for_ha "${started}" || return $?
  echo "[ci] home assistant ready after $(($(date +%s) - started)) s"

  # the files in run order; the nightly flow comes last, as it changes the configuration
  BASE="http://localhost:${PORT}" PLAN="${INFO}/plan.json" NIGHTLY_EXEC="${RUNTIME} exec -e TOKEN -e SITE=${SITE} -e WORK_PATH=${WORK_PATH} ${NAME}" \
    python3 -I -m pytest -p no:cacheprovider -v --durations=5 \
    --screenshot only-on-failure --full-page-screenshot --output "${REPO_PATH}/build/gate" \
    "${HERE}/gate/test_backend.py" "${HERE}/gate/test_browser.py" "${HERE}/gate/test_nightly.py" ${PYTEST_ARGS[@]+"${PYTEST_ARGS[@]}"} || rc=$?
  # pytest exits 3 from the token fixture (and on an internal error); any other failure (usage, collection, no test selected) is a failed check
  if [[ ${rc} -ne 0 && ${rc} -ne ${INFRA} ]]; then
    rc=1
  fi
  if [[ ${rc} -ne 0 ]]; then
    "${RUNTIME}" exec "${NAME}" tail -n 40 "${WORK_PATH}/ha.log" >&2 || true
  fi
  echo "[ci] attempt took $(($(date +%s) - started)) s, exit ${rc}"
  return "${rc}"
}

function wait_for_ha() {
  local started=${1}
  until [[ "$(curl -s -o /dev/null -w '%{http_code}' "http://localhost:${PORT}/manifest.json" || true)" == "200" ]]; do
    if [[ $(($(date +%s) - started)) -gt ${STARTUP_TIMEOUT} ]]; then
      echo "[ci] ERROR: home assistant did not start within ${STARTUP_TIMEOUT} s" >&2
      "${RUNTIME}" exec "${NAME}" tail -n 40 "${WORK_PATH}/ha.log" >&2 || true
      return "${INFRA}"
    fi
    sleep 1
  done
}
#endregion

trap cleanup EXIT

# an infrastructure failure gets one retry, a failed check never does
rc=0
attempt || rc=$?
if [[ ${rc} -eq ${INFRA} ]]; then
  echo "[ci] infrastructure failure, retrying once" >&2
  rc=0
  attempt || rc=$?
fi
exit "${rc}"
