#!/bin/sh
set -eu

BACKUP_ROOT="${BACKUP_ROOT:-/backups}"
INTERVAL="${BACKUP_INTERVAL_SECONDS:-86400}"
KEEP_DAILY="${BACKUP_RETENTION_DAILY:-7}"
KEEP_WEEKLY="${BACKUP_RETENTION_WEEKLY:-4}"

run_backup() {
  TS="$(date -u +%Y%m%d_%H%M%S)"
  DAY_DIR="${BACKUP_ROOT}/daily"
  WEEK_DIR="${BACKUP_ROOT}/weekly"
  mkdir -p "${DAY_DIR}" "${WEEK_DIR}"

  OUT_DUMP="${DAY_DIR}/noteforge_${TS}.dump"
  echo "[backup] Running pg_dump -Fc -> ${OUT_DUMP}"
  PGPASSWORD="${POSTGRES_PASSWORD}" pg_dump \
    -h db -U "${POSTGRES_USER}" -d "${POSTGRES_DB}" \
    -Fc -f "${OUT_DUMP}"

  # Optional age encryption when BACKUP_AGE_RECIPIENT is configured
  if [ -n "${BACKUP_AGE_RECIPIENT:-}" ] && command -v age >/dev/null 2>&1; then
    age -r "${BACKUP_AGE_RECIPIENT}" -o "${OUT_DUMP}.age" "${OUT_DUMP}"
    rm -f "${OUT_DUMP}"
    OUT_DUMP="${OUT_DUMP}.age"
    echo "[backup] Encrypted dump with age -> ${OUT_DUMP}"
  fi

  # Sunday snapshot copied to weekly tier
  if [ "$(date -u +%u)" = "7" ]; then
    cp -f "${OUT_DUMP}" "${WEEK_DIR}/$(basename "${OUT_DUMP}")"
  fi

  # Mirror MinIO bucket if mc is available
  if command -v mc >/dev/null 2>&1; then
    mc alias set nfminio "${MINIO_ENDPOINT:-http://minio:9000}" "${MINIO_ROOT_USER}" "${MINIO_ROOT_PASSWORD}" >/dev/null 2>&1 || true
    mkdir -p "${BACKUP_ROOT}/minio_mirror"
    mc mirror --overwrite "nfminio/${MINIO_BUCKET:-noteforge-files}" "${BACKUP_ROOT}/minio_mirror" >/dev/null 2>&1 || echo "[backup] MinIO mirror skipped (bucket empty or unreachable)"
  fi

  # Retain latest KEEP_DAILY daily and KEEP_WEEKLY weekly dumps
  ls -1t "${DAY_DIR}"/noteforge_*.dump* 2>/dev/null | tail -n +$((KEEP_DAILY + 1)) | xargs -r rm -f
  ls -1t "${WEEK_DIR}"/noteforge_*.dump* 2>/dev/null | tail -n +$((KEEP_WEEKLY + 1)) | xargs -r rm -f
  echo "[backup] Complete (${TS})."
}

if [ "${1:-}" = "--once" ]; then
  run_backup
  exit 0
fi

# Initial backup on boot, then loop
run_backup || echo "[backup] Initial backup warning"
while true; do
  sleep "${INTERVAL}"
  run_backup || echo "[backup] Scheduled backup warning"
done
