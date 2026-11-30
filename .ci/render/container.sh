#!/bin/bash
# Runs inside the Home Assistant container after run.sh installed bash, bsdtar and git: lifecycle steps, validator, check_config, CI config assembly.
# Environment: REPO_PATH (read-only repo), WORK_PATH, SITE, SIZE_BUDGET_KB.
# Exit codes: 0 ok, 1 a check failed, 3 the component download failed (a network problem or a bad pin, run.sh retries once).
set -euo pipefail

REPO_PATH=${REPO_PATH:-/repo}
WORK_PATH=${WORK_PATH:-/work}
SITE=${SITE:-vie}
export PYTHONDONTWRITEBYTECODE=1

DATA="${WORK_PATH}/data"
STATE="${WORK_PATH}/state"

#region functions
# Run a lifecycle step; exit 0 and 1 are fine, anything else fails the gate.
function step() {
  local name="${1}"
  local rc=0
  shift
  bash "${REPO_PATH}/lifecycle/${name}.sh" "$@" || rc=$?
  echo "[ci] step ${name} exit code: ${rc}"
  if [[ ${rc} -gt 1 ]]; then
    echo "[ci] ERROR: step ${name} failed" >&2
    [[ "${name}" == "prepare" ]] && exit 3
    exit 1
  fi
}
#endregion

echo "[ci] python $(python3 -c 'import platform; print(platform.python_version())'), home assistant $(python3 -c 'import homeassistant.const as c; print(c.__version__)')"

mkdir -p "${DATA}" "${STATE}"
step configuration "${DATA}" "${REPO_PATH}" "${SITE}" "${DATA}"
step prepare "${DATA}" "${REPO_PATH}" "${STATE}"
SITE="${SITE}" step render "${DATA}" "${REPO_PATH}"

python3 -I "${REPO_PATH}/.ci/validate/validate_output.py" "${DATA}/dashboard_generated" ${SIZE_BUDGET_KB:+--max-size-kb "${SIZE_BUDGET_KB}"}

cp "${REPO_PATH}/.ci/secrets.yaml" "${DATA}/secrets.yaml"
set -a
# shellcheck source=/dev/null
source "${REPO_PATH}/.ci/env"
set +a
echo "[ci] check_config on the merged configuration, an ERROR line fails it like in sync.sh"
bash "${REPO_PATH}/lifecycle/check_config.sh" "${DATA}"

PYTHONPATH="${REPO_PATH}/scripts" python3 -P "${REPO_PATH}/.ci/render/assemble.py" --repo "${REPO_PATH}" --data "${DATA}" --ci "${WORK_PATH}/ci" --info "${WORK_PATH}/info" --site "${SITE}"
