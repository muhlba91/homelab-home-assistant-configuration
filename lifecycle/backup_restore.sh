#!/bin/bash
set -euo pipefail

DATA_PATH=${1}

#region global configuration
S3_ASSETS_BUCKET_BACKUP_PATH="${S3_ASSETS_BUCKET}/${S3_ASSETS_BUCKET_PATH}/home-assistant"
#endregion

#region functions
# Whether secrets.yaml exists in DATA_PATH.
function data_exists() {
  test -f "${DATA_PATH}/secrets.yaml"
}

# Run s3cmd against the Scaleway endpoint with the shared flags.
function s3() {
  s3cmd --access_key="${SCW_ACCESS_KEY}" --secret_key="${SCW_SECRET_KEY}" --host="https://s3.${SCW_DEFAULT_REGION}.scw.cloud" --host-bucket="https://%(bucket)s.s3.${SCW_DEFAULT_REGION}.scw.cloud" --recursive --force "$@"
}

# Mirror the current .storage folder to S3.
function backup() {
  echo "[backup_restore] backing up..."

  # sync --delete-removed would mirror an empty or damaged .storage to S3 and delete the backup
  if [ ! -s "${DATA_PATH}/.storage/core.config_entries" ]; then
    echo "[backup_restore] WARNING: ${DATA_PATH}/.storage/core.config_entries is missing or empty, skipping backup to keep the one in S3" >&2
    return 0
  fi

  echo "[backup_restore] uploading storage..."
  local s3ignore
  s3ignore="$(dirname "${BASH_SOURCE[0]}")/../.s3ignore"
  s3 --delete-removed --exclude-from "${s3ignore}" sync "${DATA_PATH}/.storage/" "s3://${S3_ASSETS_BUCKET_BACKUP_PATH}/"
}

# Wipe DATA_PATH and restore .storage from S3.
function restore() {
  echo "[backup_restore] restoring..."

  echo "[backup_restore] wiping data..."
  mkdir -p "${DATA_PATH:?}"
  find "${DATA_PATH}" -mindepth 1 -maxdepth 1 -exec rm -rf -- {} +
  mkdir -p "${DATA_PATH}/.storage"

  echo "[backup_restore] downloading and restoring storage..."
  s3 sync "s3://${S3_ASSETS_BUCKET_BACKUP_PATH}/" "${DATA_PATH}/.storage/"
}
#endregion

#region log configuration
echo "[backup_restore] using S3 bucket and path: ${S3_ASSETS_BUCKET_BACKUP_PATH}"
#endregion

#region backup or restore
# if data exists we perform a backup; otherwise restore to a fresh setup
if data_exists; then
  backup
else
  restore
fi
#endregion
