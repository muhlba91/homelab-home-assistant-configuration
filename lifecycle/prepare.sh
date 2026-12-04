#!/bin/bash
set -euo pipefail

DATA_PATH=${1}
SOURCE_PATH=${2:-.}
STATE_PATH=${3:-$(mktemp -d)}

installer="$(dirname "${BASH_SOURCE[0]}")/../scripts/components/install.py"

# exit codes: 0=unchanged  1=changed+applied  2=error
# exec, so a timeout of the caller kills the installer itself and not only this wrapper
exec python3 -I -B "${installer}" "${DATA_PATH}" "${SOURCE_PATH}" "${STATE_PATH}"
