#!/bin/bash
# Runs Home Assistant's check_config on a config folder; an ERROR line fails it too (a broken automation exits 0).
# Usage: check_config.sh CONFIG [LOG]; exit codes: 0 passed, the check's exit code (124, 137, 143 on a timeout), 1 an ERROR line.
set -euo pipefail

CONFIG=${1}
LOG=${2:-}
CHECK_CONFIG_TIMEOUT=${CHECK_CONFIG_TIMEOUT:-180}
read -ra command <<< "${CHECK_CONFIG_COMMAND:-python3 -m homeassistant --script check_config}"

output=$(mktemp)
trap 'rm -f "${output}"' EXIT
rc=0
# fd 9 is the lock of sync.sh, a leftover child must not keep it
timeout -k 10 "${CHECK_CONFIG_TIMEOUT}" "${command[@]}" -c "${CONFIG}" > "${output}" 2>&1 9>&- || rc=$?
if [[ -n "${LOG}" ]]; then
  cp "${output}" "${LOG}"
else
  cat "${output}"
fi
if [[ ${rc} -eq 0 ]] && grep -q '^ERROR:' "${output}"; then
  echo "[check_config] ERROR: the check logged ERROR lines" >&2
  rc=1
fi
exit "${rc}"
