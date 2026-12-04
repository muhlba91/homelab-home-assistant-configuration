#!/bin/bash
# Renders the dashboards of the site into OUTPUT_PATH, replacing its content; warnings go to stderr.
# Usage: render.sh DATA_PATH SOURCE_PATH; exit codes: 0 rendered, 2 error.
set -euo pipefail

DATA_PATH=${1}
SOURCE_PATH=${2:-.}
SITE=${SITE:-vie}
PYTHON=${PYTHON:-python3}
OUTPUT_PATH=${OUTPUT_PATH:-${DATA_PATH}/dashboard_generated}
GENERATOR_TIMEOUT=${GENERATOR_TIMEOUT:-120}

rm -rf "${OUTPUT_PATH}"
mkdir -p "${OUTPUT_PATH}"
echo "[render] rendering site ${SITE} into ${OUTPUT_PATH}..."
# fd 9 is the lock of sync.sh; BusyBox timeout leaves a watcher behind that would keep it
if ! timeout "${GENERATOR_TIMEOUT}" "${PYTHON}" -I -B "${SOURCE_PATH}/scripts/dashboard" --site "${SITE}" \
  --out "${OUTPUT_PATH}" --www-root "${DATA_PATH}/www" 9>&-; then
  echo "[render] ERROR: the generator failed or timed out" >&2
  exit 2
fi
echo "[render] done."
