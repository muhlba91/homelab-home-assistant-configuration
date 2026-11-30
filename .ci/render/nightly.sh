#!/bin/bash
# Nightly flow in the HA container: a changed tree is checked, swapped in and restarted through a stub endpoint.
# Environment: TOKEN (access token of the CI user), REPO_PATH, WORK_PATH, SITE. Exit codes: 0 ok, 1 an assertion failed.
set -euo pipefail

REPO_PATH=${REPO_PATH:-/repo}
WORK_PATH=${WORK_PATH:-/work}
SITE=${SITE:-vie}
CI="${WORK_PATH}/ci"
COPY="${WORK_PATH}/nightly/repo"
STATE="${WORK_PATH}/nightly/state"
POSTS="${WORK_PATH}/nightly/restart_posts"
STUB_PORT=18123
PROBE=automation/ci_nightly_flow.yaml

#region functions
function last_result() {
  { wget -q -T 5 -O - --header "Authorization: Bearer ${TOKEN}" \
    http://127.0.0.1:8123/api/states/input_datetime.sync_last_result 2> /dev/null || true; } \
    | sed -n 's/.*"timestamp": *\([0-9.]*\).*/\1/p'
}

function restarts() {
  grep -c "^POST /api/services/homeassistant/restart Bearer ${TOKEN}$" "${POSTS}" 2> /dev/null || true
}

function fail() {
  echo "fail: nightly flow: ${1}" >&2
  tail -n 20 "${STATE}/sync.log" >&2 || true
  exit 1
}
#endregion

# the copy carries only the CI config tree, so the sync does not replace the CI configuration
rm -rf "${WORK_PATH}/nightly"
for item in lifecycle scripts common sites; do
  mkdir -p "${COPY}/${item}"
  cp -R "${REPO_PATH}/${item}/." "${COPY}/${item}/"
done
rm -rf "${COPY}/common/configuration" "${COPY}/sites/${SITE}/configuration"
mkdir -p "${COPY}/common/configuration" "${COPY}/sites/${SITE}/configuration"
for item in configuration.yaml secrets.yaml automation shell_command rest_command input_datetime lovelace packages; do
  cp -R "${CI}/${item}" "${COPY}/common/configuration/"
done
cat > "${COPY}/common/configuration/${PROBE}" << 'EOF'
- id: 6f0b8f1e-3a3c-4d0e-9d57-0c2f2b7e1a11
  alias: "CI Nightly Flow"
  triggers:
    - trigger: event
      event_type: ci_nightly_flow
  actions:
    - delay: "00:00:01"
EOF

# keep the component hashes of prepare, so the run downloads nothing
mkdir -p "${STATE}"
cp -R "${WORK_PATH}/state/." "${STATE}/"

# records every POST as "POST <path> <authorization>" and answers 200
python3 -I -c '
import http.server, sys
class Stub(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        auth = self.headers.get("Authorization", "")
        with open(sys.argv[2], "a") as log:
            log.write(f"POST {self.path} {auth}\n")
        self.send_response(200)
        self.end_headers()
    def log_message(self, *args):
        pass
http.server.HTTPServer(("127.0.0.1", int(sys.argv[1])), Stub).serve_forever()
' "${STUB_PORT}" "${POSTS}" &
stub=$!
trap 'kill "${stub}" 2> /dev/null || true' EXIT
sleep 1

# the check needs the stand-in environment that the CI instance runs with
set -a
# shellcheck source=../env
source "${REPO_PATH}/.ci/env"
set +a
export CONFIG_PATH="${CI}" STATE_PATH="${STATE}" REPO_PATH="${COPY}" SITE SYNC_HA_TOKEN="${TOKEN}"
export SYNC_RESTART_URL="http://127.0.0.1:${STUB_PORT}/api/services/homeassistant/restart"
# stands in for the cluster wrapper that shell_command.sync_configuration_started calls
mkdir -p /scripts
cat > /scripts/sync_configuration.sh << EOF
#!/bin/sh
export CONFIG_PATH="${CI}" STATE_PATH="${STATE}" REPO_PATH="${COPY}" SITE="${SITE}"
exec bash "${COPY}/lifecycle/sync.sh" "\$@"
EOF
chmod +x /scripts/sync_configuration.sh

before=$(last_result)
bash "${COPY}/lifecycle/sync.sh" run || fail "sync.sh exited with $?"
grep -q '^\[sync\] check_config passed$' "${STATE}/sync.log" || fail "(1) check_config did not pass on the staged tree"
[[ -f "${CI}/${PROBE}" ]] || fail "(1) the new automation was not swapped into the live tree"
[[ -f "${STATE}/restart_needed" ]] || fail "(2) restart_needed is missing after a swap"
[[ "$(restarts)" -eq 1 ]] || fail "(2) the restart endpoint got $(restarts) POSTs with the token, expected 1"
after=$(last_result)
[[ -n "${after}" && "${after}" != "${before}" ]] || fail "(3) input_datetime.sync_last_result did not change"

# the start of Home Assistant clears the marker through the shell command and the wrapper
wget -q -T 60 -O /dev/null --header "Authorization: Bearer ${TOKEN}" --header 'Content-Type: application/json' \
  --post-data '{}' http://127.0.0.1:8123/api/services/shell_command/sync_configuration_started \
  || fail "(4) shell_command.sync_configuration_started failed"
[[ ! -e "${STATE}/restart_needed" ]] || fail "(4) shell_command.sync_configuration_started did not clear restart_needed"
bash "${COPY}/lifecycle/sync.sh" run || fail "sync.sh exited with $?"
grep -q '^\[sync\] nothing changed' "${STATE}/sync.log" || fail "(5) the second run found a change"
[[ "$(restarts)" -eq 1 ]] || fail "(5) the second run restarted without a change"
echo "pass: nightly flow: checked, swapped, restarted with the token, helper set, the start cleared the marker"
