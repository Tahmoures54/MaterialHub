#!/usr/bin/env bash
#
# Encrypted off-host backup for MaterialHub PostgreSQL.
#
# Wraps the existing backup_postgres.sh with three additional layers:
#   1. GPG symmetric encryption of the dump file (passphrase from env/file).
#   2. Off-host upload to S3-compatible storage (via aws-cli) or rsync.
#   3. Retention-based cleanup of old local and remote backups.
#
# This directly addresses the Issue #9 checklist items:
#   - "Schedule encrypted off-host backups of the actual production database."
#   - "Restore a real production backup to an isolated database and verify
#      integrity."
#
# Usage:
#   # Set the encryption passphrase (required)
#   export BACKUP_ENCRYPTION_PASSPHRASE='your-strong-passphrase'
#
#   # Optionally configure S3 upload
#   export BACKUP_S3_BUCKET='s3://my-backup-bucket/materialhub'
#   export AWS_ACCESS_KEY_ID='...'
#   export AWS_SECRET_ACCESS_KEY='...'
#
#   # Or use rsync to a remote host
#   export BACKUP_RSYNC_TARGET='user@backup-host:/backups/materialhub'
#
#   # Set retention days (default: 30)
#   export BACKUP_RETENTION_DAYS=30
#
#   # Run
#   bash scripts/backup_encrypted.sh
#
#   # Or restore from an encrypted backup
#   bash scripts/backup_encrypted.sh restore backups/materialhub_20261211T050000Z.dump.gpg restore_test_db
#
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
PASSPHRASE="${BACKUP_ENCRYPTION_PASSPHRASE:-}"
S3_BUCKET="${BACKUP_S3_BUCKET:-}"
RSYNC_TARGET="${BACKUP_RSYNC_TARGET:-}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
GPG_RECIPIENT="${BACKUP_GPG_RECIPIENT:-}"  # optional: use a public key instead of symmetric

BACKUP_DIR="backups"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
log()  { printf '[backup] %s\n' "$*"; }
fail() { printf '[backup] ERROR: %s\n' "$*" >&2; exit 1; }

check_prereqs() {
    command -v gpg >/dev/null 2>&1 || fail "gpg is not installed: apt install gnupg"
    command -v sha256sum >/dev/null 2>&1 || fail "sha256sum is not installed"
    [[ -f .env.prod ]] || fail "Missing .env.prod — run from project root"
    if [[ -z "$PASSPHRASE" && -z "$GPG_RECIPIENT" ]]; then
        fail "Set BACKUP_ENCRYPTION_PASSPHRASE or BACKUP_GPG_RECIPIENT in the environment."
    fi
    if [[ -n "$S3_BUCKET" ]]; then
        command -v aws >/dev/null 2>&1 || fail "aws-cli is not installed: pip install awscli"
    fi
    if [[ -n "$RSYNC_TARGET" ]]; then
        command -v rsync >/dev/null 2>&1 || fail "rsync is not installed: apt install rsync"
    fi
}

# ---------------------------------------------------------------------------
# Step 1: Create the raw backup (delegates to existing script)
# ---------------------------------------------------------------------------
create_raw_backup() {
    log "Creating raw pg_dump backup..."
    bash "$ROOT/scripts/backup_postgres.sh"
    # The existing script prints "Backup created: backups/materialhub_XXXX.dump"
    # Find the most recent backup file
    RAW_BACKUP="$(ls -t "$BACKUP_DIR"/materialhub_*.dump 2>/dev/null | head -1)"
    [[ -f "$RAW_BACKUP" ]] || fail "Raw backup was not created."
    [[ -f "${RAW_BACKUP}.sha256" ]] || fail "Raw backup checksum file is missing."
    log "Raw backup: $RAW_BACKUP"
}

# ---------------------------------------------------------------------------
# Step 2: Encrypt with GPG
# ---------------------------------------------------------------------------
encrypt_backup() {
    ENCRYPTED="${RAW_BACKUP}.gpg"
    log "Encrypting with GPG..."

    if [[ -n "$GPG_RECIPIENT" ]]; then
        # Asymmetric encryption using a public key
        gpg --batch --yes --recipient "$GPG_RECIPIENT" \
            --output "$ENCRYPTED" --encrypt "$RAW_BACKUP"
    else
        # Symmetric encryption with passphrase
        gpg --batch --yes --passphrase "$PASSPHRASE" \
            --cipher-algo AES256 \
            --output "$ENCRYPTED" --symmetric "$RAW_BACKUP"
    fi

    [[ -s "$ENCRYPTED" ]] || fail "Encrypted file is empty."

    # Generate checksum of the encrypted file
    sha256sum "$ENCRYPTED" | awk '{print $1}' > "${ENCRYPTED}.sha256"
    log "Encrypted backup: $ENCRYPTED"
    log "SHA-256: ${ENCRYPTED}.sha256"
}

# ---------------------------------------------------------------------------
# Step 3: Verify the encrypted backup can be decrypted
# ---------------------------------------------------------------------------
verify_encryption() {
    log "Verifying decryption round-trip..."
    local tmp_decrypted
    tmp_decrypted="$(mktemp)"
    trap 'rm -f "$tmp_decrypted"' RETURN

    if [[ -n "$GPG_RECIPIENT" ]]; then
        gpg --batch --yes --decrypt --output "$tmp_decrypted" "$ENCRYPTED" 2>/dev/null || \
            fail "Decryption verification failed."
    else
        gpg --batch --yes --passphrase "$PASSPHRASE" \
            --decrypt --output "$tmp_decrypted" "$ENCRYPTED" 2>/dev/null || \
            fail "Decryption verification failed."
    fi

    # Verify the decrypted content matches the original
    local original_hash decrypted_hash
    original_hash="$(sha256sum "$RAW_BACKUP" | awk '{print $1}')"
    decrypted_hash="$(sha256sum "$tmp_decrypted" | awk '{print $1}')"

    [[ "$original_hash" == "$decrypted_hash" ]] || \
        fail "Decrypted content does not match original. Aborting."

    log "Decryption verification passed (SHA-256 match)."
}

# ---------------------------------------------------------------------------
# Step 4: Upload to off-host storage
# ---------------------------------------------------------------------------
upload_offhost() {
    if [[ -n "$S3_BUCKET" ]]; then
        log "Uploading to S3: $S3_BUCKET/"
        aws s3 cp "$ENCRYPTED" "$S3_BUCKET/" \
            --sse AES256 \
            --metadata "sha256=$(cat "${ENCRYPTED}.sha256")" \
            --metadata "created=$STAMP"
        aws s3 cp "${ENCRYPTED}.sha256" "$S3_BUCKET/"
        log "S3 upload complete."
    elif [[ -n "$RSYNC_TARGET" ]]; then
        log "Uploading via rsync: $RSYNC_TARGET/"
        rsync -avz --chmod=600 "$ENCRYPTED" "${ENCRYPTED}.sha256" "$RSYNC_TARGET/"
        log "rsync upload complete."
    else
        log "No off-host target configured (BACKUP_S3_BUCKET or BACKUP_RSYNC_TARGET)."
        log "Encrypted backup is only stored locally."
    fi
}

# ---------------------------------------------------------------------------
# Step 5: Retention cleanup
# ---------------------------------------------------------------------------
cleanup_old_backups() {
    log "Cleaning up backups older than $RETENTION_DAYS days..."

    # Clean local encrypted backups
    find "$BACKUP_DIR" -name 'materialhub_*.dump.gpg' -mtime +"$RETENTION_DAYS" -print -delete 2>/dev/null || true
    find "$BACKUP_DIR" -name 'materialhub_*.dump.gpg.sha256' -mtime +"$RETENTION_DAYS" -print -delete 2>/dev/null || true

    # Clean local raw backups (keep only the encrypted versions)
    find "$BACKUP_DIR" -name 'materialhub_*.dump' -not -name '*.gpg' -mtime +1 -print -delete 2>/dev/null || true
    find "$BACKUP_DIR" -name 'materialhub_*.dump.sha256' -mtime +1 -print -delete 2>/dev/null || true

    # Clean remote S3 backups
    if [[ -n "$S3_BUCKET" ]]; then
        local cutoff_date
        cutoff_date="$(date -u -d "$RETENTION_DAYS days ago" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null || \
                       date -u -v-"${RETENTION_DAYS}d" +%Y-%m-%dT%H:%M:%SZ 2>/dev/null)"
        if [[ -n "$cutoff_date" ]]; then
            log "Cleaning S3 backups older than $cutoff_date..."
            aws s3 ls "$S3_BUCKET/" | awk '{print $4}' | \
              while IFS= read -r key; do
                local file_date
                file_date="$(echo "$key" | grep -oE '[0-9]{8}T[0-9]{6}Z' || true)"
                if [[ -n "$file_date" ]]; then
                    local file_epoch backup_epoch
                    file_epoch="$(date -u -d "${file_date:0:8} ${file_date:9:6}" +%s 2>/dev/null || true)"
                    backup_epoch="$(date -u -d "$cutoff_date" +%s 2>/dev/null || true)"
                    if [[ -n "$file_epoch" && -n "$backup_epoch" && "$file_epoch" -lt "$backup_epoch" ]]; then
                        aws s3 rm "$S3_BUCKET/$key" 2>/dev/null && log "  Removed remote: $key"
                    fi
                fi
            done || true
        fi
    fi

    log "Retention cleanup complete."
}

# ---------------------------------------------------------------------------
# Restore mode: decrypt + restore into an isolated database
# ---------------------------------------------------------------------------
do_restore() {
    local encrypted_file="$1"
    local target_db="$2"

    [[ -f "$encrypted_file" ]] || fail "Encrypted backup file not found: $encrypted_file"
    [[ -f "${encrypted_file}.sha256" ]] || fail "Checksum file missing: ${encrypted_file}.sha256"
    [[ "$target_db" =~ ^[A-Za-z0-9_]+$ ]] || fail "Target DB name must be alphanumeric + underscore."

    # Verify checksum
    local expected actual
    expected="$(tr -d '[:space:]' < "${encrypted_file}.sha256")"
    actual="$(sha256sum "$encrypted_file" | awk '{print $1}')"
    [[ "$expected" == "$actual" ]] || fail "Checksum mismatch on encrypted file."

    # Decrypt to a temporary file
    local tmp_dump
    tmp_dump="$(mktemp --suffix=.dump)"
    trap 'rm -f "$tmp_dump"' EXIT

    log "Decrypting backup..."
    if [[ -n "$GPG_RECIPIENT" ]]; then
        gpg --batch --yes --decrypt --output "$tmp_dump" "$encrypted_file"
    else
        [[ -n "$PASSPHRASE" ]] || fail "Set BACKUP_ENCRYPTION_PASSPHRASE for decryption."
        gpg --batch --yes --passphrase "$PASSPHRASE" \
            --decrypt --output "$tmp_dump" "$encrypted_file"
    fi

    [[ -s "$tmp_dump" ]] || fail "Decrypted file is empty."

    # Delegate to the existing restore script
    log "Restoring into isolated database: $target_db"
    bash "$ROOT/scripts/restore_postgres.sh" "$tmp_dump" "$target_db"
    log "Restore complete. Drop the target database when done: docker compose --env-file .env.prod -f docker-compose.production.yml exec db dropdb -U \$POSTGRES_USER $target_db"
}

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
main() {
    if [[ "${1:-}" == "restore" ]]; then
        shift
        [[ $# -eq 2 ]] || fail "Usage: $0 restore ENCRYPTED_FILE.gpg TARGET_DB_NAME"
        do_restore "$1" "$2"
        exit 0
    fi

    check_prereqs
    umask 077
    mkdir -p "$BACKUP_DIR"

    create_raw_backup
    encrypt_backup
    verify_encryption
    upload_offhost
    cleanup_old_backups

    log "Encrypted backup pipeline complete."
    log "  Encrypted file: $ENCRYPTED"
    log "  Checksum:       ${ENCRYPTED}.sha256"
    if [[ -n "$S3_BUCKET" ]]; then
        log "  S3 location:    $S3_BUCKET/$(basename "$ENCRYPTED")"
    elif [[ -n "$RSYNC_TARGET" ]]; then
        log "  rsync target:   $RSYNC_TARGET/$(basename "$ENCRYPTED")"
    fi
    log ""
    log "To restore: bash scripts/backup_encrypted.sh restore $ENCRYPTED restore_test_db"
}

main "$@"
