#!/bin/bash
# Deploys the repository: builds a staged tree, checks it, swaps it into the config folder and restarts on a change.
# Usage: sync.sh run | true | started; true is the startup path of the init container and always exits 0.
set -euo pipefail

USAGE="usage: sync.sh run | true | started"
case "${1:-}" in
  true)
    MODE=startup
    # the startup path never fails the pod, not even on a usage error
    if [[ $# -gt 1 ]]; then
      echo "[sync] WARNING: ignoring the extra arguments of true" >&2
    fi
    ;;
  run | started)
    MODE=${1}
    [[ $# -eq 1 ]] || { echo "${USAGE}" >&2; exit 2; }
    ;;
  *)
    echo "${USAGE}" >&2
    exit 2
    ;;
esac

CONFIG_PATH=${CONFIG_PATH:-${DATA_PATH:-/config}}
STATE_PATH=${STATE_PATH:-${CONFIG_PATH}/.sync_state}
SITE=${SITE:-vie}
HA_URL=http://127.0.0.1:8123
RESTART_URL=${SYNC_RESTART_URL:-${HA_URL}/api/services/homeassistant/restart}
NTFY_TOPIC=tuxnet-home
# startup holds the pod back, so it waits less than the nightly run
if [[ "${MODE}" == "startup" ]]; then
  PREPARE_TIMEOUT=${PREPARE_TIMEOUT:-300}
else
  PREPARE_TIMEOUT=${PREPARE_TIMEOUT:-900}
fi

STAGING="${CONFIG_PATH}/.sync_staging"
ASIDE="${CONFIG_PATH}/.sync_aside"
MANIFEST="${STATE_PATH}/tree.manifest"
CHANGES="${STATE_PATH}/changes"
RESTART_NEEDED="${STATE_PATH}/restart_needed"
# changed paths that need no restart, as [[ == ]] patterns where * also matches /;
# Home Assistant reads YAML dashboards again when their mtime changes, and the tablets reload by themselves
NO_RESTART=("dashboard_generated/dashboards/*" ".gitkeep" "*/.gitkeep" "secrets.enc.yaml")
FAILURES=()
LINKED=()
OLD_TOPS=""
NEW_TOPS=""
LIFECYCLE=""

#region functions
# Print a value of the live secrets.yaml, else of the staged one; fail if there is none.
function secret() {
  local file
  local line
  local value
  for file in "${CONFIG_PATH}/secrets.yaml" "${STAGING}/secrets.yaml"; do
    line=$(grep -m1 -E "^${1}[[:space:]]*:" "${file}" 2> /dev/null) || continue
    value=${line#*:}
    value=$(printf '%s' "${value%%#*}" | tr -d "\"' \t\r")
    if [[ -n "${value}" ]]; then
      printf '%s' "${value}"
      return 0
    fi
  done
  return 1
}

# Print the long-lived access token: SYNC_HA_TOKEN, else the secret sync_ha_token.
function ha_token() {
  if [[ -n "${SYNC_HA_TOKEN:-}" ]]; then
    printf '%s' "${SYNC_HA_TOKEN}"
    return 0
  fi
  secret sync_ha_token
}

# Send a failure to ntfy like rest_command.ntfy_notify; an unreachable ntfy only logs and never fails the run.
function notify() {
  local url
  local payload
  local auth=()
  echo "[sync] ERROR: ${1}" >&2
  if ! url=$(secret ntfy_url); then
    echo "[sync] ERROR: no secret ntfy_url, the notice stays in the log" >&2
    return 0
  fi
  if [[ -n "${NTFY_AUTH_TOKEN:-}" ]]; then
    auth=(-H "Authorization: ${NTFY_AUTH_TOKEN}")
  fi
  payload=$(python3 -I -c '
import json, sys
print(json.dumps({"topic": sys.argv[1], "title": "Sync Configuration FAILED", "message": sys.argv[2], "tags": ["warning"]}))
' "${NTFY_TOPIC}" "${1}")
  # -s keeps the URL out of the log, it may hold credentials
  if ! curl -fs -m 10 -o /dev/null ${auth[@]+"${auth[@]}"} -H 'Content-Type: application/json' -d "${payload}" \
    "${url}" 9>&-; then
    echo "[sync] ERROR: failed to send the notice to ntfy" >&2
  fi
}

# POST JSON to Home Assistant with the token; print the HTTP status and fail unless it is 2xx.
function ha_post() {
  local code
  code=$(curl -s -m 60 -o /dev/null -w '%{http_code}' -H "Authorization: Bearer ${TOKEN}" \
    -H 'Content-Type: application/json' -d "${2}" "${1}" 9>&-) || true
  printf '%s' "${code:-000}"
  [[ "${code}" == 2?? ]]
}

# Print up to 3 lines of stdin for a notice, each cut to 160 characters, without color codes.
# Lines with credentials go; the value after "got" (voluptuous) and of secret-like keys never reach the notice.
function redact() {
  grep -vE 'Authorization|Bearer |://[^/[:space:]@]*:[^/[:space:]@]*@' | head -n 3 | python3 -I -c '
import re, sys
lines = []
for line in sys.stdin:
    line = re.sub(r"\x1b\[[0-9;]*m", "", line).strip()
    line = re.split(r"(?i)\sgot\s", line, maxsplit=1)[0]
    lines.append(re.sub(r"(?i)((password|token|secret|key)\w*\s*[=:]).*", r"\1 <redacted>", line)[:160])
print(" ".join(lines))
' || true
}

# Always exit 0 in startup mode; in run mode notify an unexpected abort.
function on_exit() {
  local rc=$?
  if [[ "${MODE}" == "startup" ]]; then
    if [[ ${rc} -ne 0 ]]; then
      echo "[sync] ERROR: aborted with exit ${rc}, continuing startup" >&2
    fi
    exit 0
  fi
  if [[ "${MODE}" == "run" && ${rc} -ne 0 ]]; then
    notify "sync.sh aborted with exit ${rc}" || true
  fi
}

# Run one step; exit code 1 is a change (prepare), 2 or more an error that adds a line to FAILURES.
# prepare downloads under a limit, so a blackholed network cannot stall the start.
function run_step() {
  local name="${1}"
  local err="${STATE_PATH}/${name}.err"
  local rc=0
  local detail
  shift
  if [[ "${name}" == "prepare" ]]; then
    timeout -k 10 "${PREPARE_TIMEOUT}" bash "${LIFECYCLE}/${name}.sh" "$@" 2> "${err}" 9>&- || rc=$?
  else
    bash "${LIFECYCLE}/${name}.sh" "$@" 2> "${err}" 9>&- || rc=$?
  fi
  cat "${err}" >&2
  echo "[sync] step ${name} exit code: ${rc}"
  if [[ ${rc} -ge 2 ]]; then
    detail=$(grep -vi 'warning' "${err}" | redact || true)
    FAILURES+=("${name} failed (exit ${rc})${detail:+: ${detail}}")
  fi
}

function run_steps() {
  export CHANGED_FILE="${CHANGES}"
  : > "${CHANGES}"
  rm -rf "${STAGING}"
  run_step configuration "${CONFIG_PATH}" "${REPO_PATH}" "${SITE}" "${STAGING}"
  run_step prepare "${CONFIG_PATH}" "${REPO_PATH}" "${STATE_PATH}"
  SITE="${SITE}" OUTPUT_PATH="${STAGING}/dashboard_generated" run_step render "${CONFIG_PATH}" "${REPO_PATH}"
}

# Print "sha256  path" for each file below a directory, sorted, paths relative to it.
function manifest_dir() {
  local file
  local hash
  while IFS= read -rd '' file; do
    hash=$(sha256sum "${file}") || return 1
    printf '%s  %s\n' "${hash%% *}" "${file#"${1}"/}"
  done < <(find "${1}" -type f -print0) | LC_ALL=C sort
}

# Print the sorted paths of a manifest file; a missing file counts as empty.
function manifest_paths() {
  if [[ -f "${1}" ]]; then
    sed 's/^[0-9a-f]\{64\}  //' "${1}" | LC_ALL=C sort
  fi
}

# Print the paths added, modified or deleted between the deployed and the staged manifest.
function tree_changes() {
  local old="${MANIFEST}"
  [[ -f "${old}" ]] || old=/dev/null
  {
    LC_ALL=C comm -23 "${old}" "${MANIFEST}.new"
    LC_ALL=C comm -13 "${old}" "${MANIFEST}.new"
  } | sed 's/^[0-9a-f]\{64\}  //' | LC_ALL=C sort -u
  [[ -f "${CONFIG_PATH}/configuration.yaml" ]] || echo "configuration.yaml"
}

# Succeed if a changed path on stdin is not on the NO_RESTART list, and log it.
function needs_restart() {
  local path
  local pattern
  while IFS= read -r path; do
    [[ -n "${path}" ]] || continue
    for pattern in "${NO_RESTART[@]}"; do
      # shellcheck disable=SC2053 # the pattern is a glob on purpose
      [[ "${path}" == ${pattern} ]] && continue 2
    done
    echo "[sync] restart needed for ${path}"
    return 0
  done
  return 1
}

# Put back entries that a killed swap left in the aside folder.
function recover_aside() {
  local entry
  [[ -d "${ASIDE}" ]] || return 0
  while IFS= read -rd '' entry; do
    if [[ -e "${CONFIG_PATH}/$(basename -- "${entry}")" ]]; then
      rm -rf "${entry}"
    else
      mv "${entry}" "${CONFIG_PATH}/$(basename -- "${entry}")"
    fi
  done < <(find "${ASIDE}" -mindepth 1 -maxdepth 1 -print0)
  rm -rf "${ASIDE}"
}

# Link the live entries the tree does not manage (custom_components, www, .storage) into the staging folder,
# so check_config sees the whole config and never touches the live one.
function link_unmanaged() {
  local entry
  local name
  while IFS= read -rd '' entry; do
    name=$(basename -- "${entry}")
    if [[ "${name}" == .sync_* || -e "${STAGING}/${name}" || -L "${STAGING}/${name}" ]] \
      || grep -qxF -- "${name}" <<< "${OLD_TOPS}"; then
      continue
    fi
    LINKED+=("${name}")
    ln -s "${entry}" "${STAGING}/${name}" || return 1
  done < <(find "${CONFIG_PATH}" -mindepth 1 -maxdepth 1 -print0)
}

function unlink_unmanaged() {
  local name
  for name in ${LINKED[@]+"${LINKED[@]}"}; do
    rm -f "${STAGING:?}/${name}" || return 1
  done
  LINKED=()
}

# Check the staged tree; print the reason and fail if it does not pass.
function check_staging() {
  local rc=0
  local reason
  local log="${STATE_PATH}/check_config.log"
  if ! link_unmanaged; then
    unlink_unmanaged || true
    echo "failed to link the live entries into ${STAGING}"
    return 1
  fi
  bash "${LIFECYCLE}/check_config.sh" "${STAGING}" "${log}" || rc=$?
  unlink_unmanaged || { echo "failed to remove the links from ${STAGING}"; return 1; }
  if [[ ${rc} -eq 0 ]]; then
    return 0
  fi
  cat "${log}" >&2 || true
  # GNU timeout exits 124, BusyBox 143 (SIGTERM), both 137 after the SIGKILL of -k; 137 and 143 may also be an outside kill
  if [[ ${rc} -eq 124 || ${rc} -eq 137 || ${rc} -eq 143 ]]; then
    echo "check_config timed out after ${CHECK_CONFIG_TIMEOUT:-180} s or was killed (exit ${rc})"
  else
    reason=$(grep -iE 'error|invalid|fail' "${log}" | redact || true)
    echo "check_config failed${reason:+: ${reason}}"
  fi
  return 1
}

# Rename one staged entry into the config path; the old one waits in the aside folder.
function swap_entry() {
  local name="${1}"
  rm -rf "${ASIDE:?}/${name:?}"
  if [[ -e "${CONFIG_PATH}/${name}" || -L "${CONFIG_PATH}/${name}" ]]; then
    mv "${CONFIG_PATH}/${name}" "${ASIDE}/${name}" || return 1
  fi
  if ! mv "${STAGING}/${name}" "${CONFIG_PATH}/${name}"; then
    if [[ -e "${ASIDE}/${name}" ]]; then
      mv "${ASIDE}/${name}" "${CONFIG_PATH}/${name}"
    fi
    return 1
  fi
}

# Swap every managed top-level entry of the staged tree in; on failure put the swapped ones back.
function swap_in() {
  local name
  local swapped=()
  mkdir -p "${ASIDE}" || return 1
  while IFS= read -r name; do
    [[ -n "${name}" ]] || continue
    if ! swap_entry "${name}"; then
      for name in ${swapped[@]+"${swapped[@]}"}; do
        rm -rf "${CONFIG_PATH:?}/${name:?}"
        if [[ -e "${ASIDE}/${name}" ]]; then
          mv "${ASIDE}/${name}" "${CONFIG_PATH}/${name}"
        fi
      done
      return 1
    fi
    swapped+=("${name}")
  done <<< "${NEW_TOPS}"
}

# Delete files that left the manifest and whose top-level entry is gone from the new tree.
function delete_removed() {
  local path
  local dir
  while IFS= read -r path; do
    if [[ -z "${path}" || "${path}" == /* || "${path}" == *..* ]] || grep -qxF -- "${path%%/*}" <<< "${NEW_TOPS}"; then
      continue
    fi
    rm -f -- "${CONFIG_PATH:?}/${path}"
    dir=$(dirname -- "${path}")
    while [[ "${dir}" != "." ]]; do
      rmdir "${CONFIG_PATH}/${dir}" 2> /dev/null || break
      dir=$(dirname -- "${dir}")
    done
  done < <(LC_ALL=C comm -23 <(manifest_paths "${MANIFEST}") <(manifest_paths "${MANIFEST}.new"))
}

# Build, check and swap; a failed step or check notifies and leaves the live tree untouched.
function deploy() {
  local tree
  local changed
  local reason
  recover_aside || { notify "failed to put back the entries of ${ASIDE}"; return 0; }
  run_steps
  if [[ ! -f "${STAGING}/configuration.yaml" ]]; then
    FAILURES+=("configuration: the staged tree has no configuration.yaml")
  fi
  # the notice reads ntfy_url from the staged secrets on a first deploy, so the staging goes after it
  if [[ ${#FAILURES[@]} -gt 0 ]]; then
    notify "$(printf '%s\n' "steps failed, the live tree stays" "${FAILURES[@]}")"
    rm -rf "${STAGING}"
    return 0
  fi
  manifest_dir "${STAGING}" > "${MANIFEST}.new"
  OLD_TOPS=$(manifest_paths "${MANIFEST}" | cut -d/ -f1 | LC_ALL=C sort -u)
  NEW_TOPS=$(manifest_paths "${MANIFEST}.new" | cut -d/ -f1 | LC_ALL=C sort -u)
  tree=$(tree_changes)
  changed=$({ printf '%s\n' "${tree}"; cat "${CHANGES}"; } | sed '/^$/d' | LC_ALL=C sort -u)
  if [[ -z "${changed}" ]]; then
    echo "[sync] nothing changed, skipping check_config"
    rm -rf "${STAGING}" "${MANIFEST}.new"
    return 0
  fi
  if ! reason=$(check_staging); then
    notify "${reason}, the live tree stays"
    rm -rf "${STAGING}" "${MANIFEST}.new"
    return 0
  fi
  echo "[sync] check_config passed"
  if [[ -n "${tree}" ]]; then
    if ! swap_in; then
      notify "failed to swap the checked tree in, the old tree stays"
      rm -rf "${STAGING}" "${MANIFEST}.new"
      return 0
    fi
    delete_removed || echo "[sync] ERROR: failed to delete the removed files" >&2
    rm -rf "${ASIDE}"
  fi
  rm -rf "${STAGING}"
  if needs_restart <<< "${changed}"; then
    touch "${RESTART_NEEDED}"
  fi
  mv "${MANIFEST}.new" "${MANIFEST}"
}

# Record the run in input_datetime.sync_last_result for the watchdog, then restart if a change waits for it.
function finish_run() {
  local code
  if ! TOKEN=$(ha_token); then
    echo "[sync] ERROR: no token (secret sync_ha_token), input_datetime.sync_last_result stays" >&2
    if [[ -f "${RESTART_NEEDED}" ]]; then
      notify "restart needed, no token (secret sync_ha_token): restart Home Assistant by hand"
    fi
    return 0
  fi
  if ! code=$(ha_post "${HA_URL}/api/services/input_datetime/set_datetime" \
    "{\"entity_id\": \"input_datetime.sync_last_result\", \"timestamp\": $(date +%s)}"); then
    echo "[sync] ERROR: failed to set input_datetime.sync_last_result (HTTP ${code})" >&2
  fi
  if [[ -f "${RESTART_NEEDED}" ]]; then
    echo "[sync] restarting Home Assistant"
    if ! code=$(ha_post "${RESTART_URL}" '{}'); then
      notify "homeassistant.restart failed (HTTP ${code}), an invalid config is refused; the next run retries"
    fi
  fi
}

function main() {
  # resolve once, so a git-sync swap cannot change the tree under a running sync
  REPO_PATH=$(cd "${REPO_PATH:-$(dirname "${BASH_SOURCE[0]}")/..}" && pwd -P)
  LIFECYCLE="${REPO_PATH}/lifecycle"
  mkdir -p "${STATE_PATH}"
  exec 9> "${STATE_PATH}/sync.lock"
  if ! flock -n 9; then
    # a run in flight may restart again, which costs one extra restart at most
    echo "[sync] another run holds the lock, leaving"
    return 0
  fi
  case "${MODE}" in
    started)
      rm -f "${RESTART_NEEDED}"
      echo "[sync] Home Assistant started, restart_needed cleared"
      ;;
    run)
      # the detached start discards stdout, so keep the log of the last run
      exec > "${STATE_PATH}/sync.log" 2>&1
      deploy
      finish_run
      ;;
    startup)
      deploy
      ;;
  esac
}
#endregion

trap on_exit EXIT
main
