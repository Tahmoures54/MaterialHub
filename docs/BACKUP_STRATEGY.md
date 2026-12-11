# MaterialHub Backup Strategy

This document describes the production backup and recovery strategy for
MaterialHub's PostgreSQL database. It addresses the "Backup and recovery"
checklist items from issue #9.

## Overview

| Layer | Script | Purpose |
|---|---|---|
| Raw dump | `scripts/backup_postgres.sh` | `pg_dump --format=custom` + SHA-256 checksum |
| Encrypted off-host | `scripts/backup_encrypted.sh` | GPG encryption + S3/rsync upload + retention |
| Restore | `scripts/restore_postgres.sh` | Restore into an isolated database + verify Alembic revision |
| Encrypted restore | `scripts/backup_encrypted.sh restore` | Decrypt + delegate to restore_postgres.sh |

## Backup pipeline

```
backup_postgres.sh          backup_encrypted.sh
     |                             |
     | pg_dump --format=custom     |
     v                             v
 materialhub_XXXX.dump  -->  GPG encrypt (AES256)
     |                             |
     | SHA-256 checksum            | SHA-256 checksum
     v                             v
 materialhub_XXXX.dump.sha256  -->  verify decryption round-trip
                                   |
                                   | upload to S3 / rsync target
                                   v
                              off-host storage
                                   |
                                   | retention cleanup (30 days)
                                   v
                              old backups deleted
```

## Configuration

All configuration is via environment variables. Set them in `.env.prod`,
a CI/CD secret store, or pass them inline.

### Required

```bash
# Encryption passphrase (symmetric GPG mode)
export BACKUP_ENCRYPTION_PASSPHRASE='your-strong-random-passphrase'
```

Or use asymmetric encryption with a GPG public key:

```bash
# Import the backup recipient's public key
gpg --import backup-public-key.asc

# Set the recipient (email or key ID)
export BACKUP_GPG_RECIPIENT='backup@your-org.com'
```

### Optional — off-host upload

```bash
# S3-compatible storage (AWS S3, MinIO, Backblaze B2, etc.)
export BACKUP_S3_BUCKET='s3://my-backup-bucket/materialhub'
export AWS_ACCESS_KEY_ID='...'
export AWS_SECRET_ACCESS_KEY='...'
export AWS_DEFAULT_REGION='us-east-1'

# Or rsync to a remote host
export BACKUP_RSYNC_TARGET='user@backup-host:/backups/materialhub'
```

### Optional — retention

```bash
# Keep backups for 30 days (default)
export BACKUP_RETENTION_DAYS=30
```

## Scheduling with cron

### Daily encrypted backup at 02:00 UTC

```cron
# /etc/cron.d/materialhub-backup
SHELL=/bin/bash
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

# Daily encrypted backup at 02:00 UTC
0 2 * * * root cd /opt/materialhub && \
  /bin/bash scripts/backup_encrypted.sh >> /var/log/materialhub-backup.log 2>&1
```

### Weekly restore rehearsal at 04:00 UTC on Sundays

```cron
# Weekly restore rehearsal: restore the latest encrypted backup into an
# isolated database and verify integrity. The target database is dropped
# automatically after verification.
0 4 * * 0 root cd /opt/materialhub && \
  LATEST=$(ls -t backups/materialhub_*.dump.gpg | head -1) && \
  /bin/bash scripts/backup_encrypted.sh restore "$LATEST" \
    rehearsal_$(date +\%Y\%m\%d) >> /var/log/materialhub-restore.log 2>&1 && \
  docker compose --env-file .env.prod -f docker-compose.production.yml exec -T db \
    sh -c 'dropdb -U "$POSTGRES_USER" rehearsal_$(date +\%Y\%m\%d)' || true
```

## Restore procedure

### From an encrypted backup

```bash
# 1. Set the decryption passphrase
export BACKUP_ENCRYPTION_PASSPHRASE='your-passphrase'

# 2. Restore into an isolated database (never overwrites production)
bash scripts/backup_encrypted.sh restore \
  backups/materialhub_20261211T020000Z.dump.gpg \
  restore_test_20261211

# 3. Verify the restored data
docker compose --env-file .env.prod -f docker-compose.production.yml exec -T db \
  psql -U "$POSTGRES_USER" -d restore_test_20261211 \
  -c "SELECT count(*) FROM alembic_version;"
docker compose --env-file .env.prod -f docker-compose.production.yml exec -T db \
  psql -U "$POSTGRES_USER" -d restore_test_20261211 \
  -c "SELECT version_num FROM alembic_version;"

# 4. Drop the test database when done
docker compose --env-file .env.prod -f docker-compose.production.yml exec -T db \
  sh -c 'dropdb -U "$POSTGRES_USER" restore_test_20261211'
```

### From a raw (unencrypted) backup

```bash
bash scripts/restore_postgres.sh \
  backups/materialhub_20261211T020000Z.dump \
  restore_test_20261211
```

## Verification checklist

After each backup, verify:

- [ ] Encrypted file exists: `ls -la backups/materialhub_*.dump.gpg`
- [ ] Checksum matches: `sha256sum -c backups/materialhub_*.dump.gpg.sha256`
- [ ] Off-host upload succeeded (check S3 or rsync log)
- [ ] Decryption round-trip passed (check script output for "Decryption verification passed")

After each restore rehearsal, verify:

- [ ] Restore script printed "Restore completed and Alembic revision validated"
- [ ] `alembic_version` table has exactly 1 row
- [ ] `version_num` matches the expected production revision (`20261210_0025`)
- [ ] Test database was dropped after verification

## Security notes

- **Never commit** `BACKUP_ENCRYPTION_PASSPHRASE` or GPG private keys to the repository.
- Store the passphrase in a secrets manager (e.g., AWS Secrets Manager, HashiCorp Vault,
  or a sealed Kubernetes secret).
- Rotate the passphrase periodically. When rotating, re-encrypt existing backups
  with the new passphrase before deleting the old ones.
- The backup script uses `umask 077` so backup files are only readable by the
  owning user.
- S3 uploads use server-side encryption (`--sse AES256`) in addition to the
  GPG encryption layer.

## Issue #9 checklist mapping

| Issue #9 item | Addressed by |
|---|---|
| "Schedule encrypted off-host backups" | `backup_encrypted.sh` with cron (see above) |
| "Restore a real production backup to an isolated database" | `backup_encrypted.sh restore` + `restore_postgres.sh` |
| "Verify integrity" | SHA-256 checksum + Alembic revision verification + decryption round-trip |
