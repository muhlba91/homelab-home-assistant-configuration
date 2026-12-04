#!/bin/bash
# Builds the merged config tree (site overrides common) with the generated packages into an empty folder.
# Usage: configuration.sh DATA_PATH SOURCE_PATH SITE OUT_PATH; exit codes: 0 built, 2 error.
set -euo pipefail

# the first argument, DATA_PATH, is not used
SOURCE_PATH=${2:-.}
SITE=${3:-vie}
OUT_PATH=${4}
PYTHON=${PYTHON:-python3}
GENERATOR_TIMEOUT=${GENERATOR_TIMEOUT:-120}

#region functions
function fail() {
  echo "[configuration] ERROR: ${1}" >&2
  exit 2
}

function build() {
  rm -rf "${OUT_PATH}"
  mkdir -p "${OUT_PATH}" || return 1
  cp -R "${SOURCE_PATH}/common/configuration/." "${OUT_PATH}/" || return 1
  cp -R "${SOURCE_PATH}/sites/${SITE}/configuration/." "${OUT_PATH}/" || return 1
}

function build_packages() {
  mkdir -p "${OUT_PATH}/packages" || return 1
  timeout "${GENERATOR_TIMEOUT}" "${PYTHON}" -I -B "${SOURCE_PATH}/scripts/dashboard" --site "${SITE}" \
    --packages-out "${OUT_PATH}/packages" 9>&-
}
#endregion

# the build wipes OUT_PATH, so it must not hold anything else
if [[ -e "${OUT_PATH}" && -n "$(ls -A "${OUT_PATH}")" ]]; then
  fail "${OUT_PATH} is not empty"
fi
echo "[configuration] building the merged tree..."
build || fail "failed to build ${OUT_PATH}"
build_packages || fail "failed to write the packages into ${OUT_PATH}"
echo "[configuration] done."
