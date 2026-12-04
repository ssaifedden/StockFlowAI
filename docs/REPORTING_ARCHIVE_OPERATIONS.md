# Reporting event archive operations

## Purpose and data flow

The microservices Compose stack includes a dedicated `reporting-archive-worker`.
It runs the Reporting Service management command:

```bash
python manage.py archive_events --path /var/lib/stockflow/archive/events.jsonl
```

The worker consumes the durable RabbitMQ queue `stockflow.events.archive`, validates the event envelope, appends each valid envelope to a JSON Lines file, flushes and calls `fsync`, and only then acknowledges the RabbitMQ delivery. Malformed envelopes are preserved in a sibling `.invalid.jsonl` file for investigation. A disk write failure causes the delivery to be requeued.

The archive is mounted on the named Docker volume `reporting-archive-data`. It is separate from the Reporting projection database and is not a substitute for a backup.

## Important limits

- The queue/archive only captures events published after the archive queue binding exists. It cannot recreate events from before the worker/queue was established.
- The JSONL file is append-only during normal operation. Do not edit, truncate, or replace it while the worker is running.
- The worker uses one archive file and does not implement automatic rotation, retention, off-host replication, or encryption at rest. Operators must arrange monitored backups and storage-capacity alerts before production use.
- The invalid archive is not automatically imported. Review it and repair only from an authoritative source; never invent event IDs or timestamps.
- A queue can accumulate messages while the worker is unavailable. Monitor RabbitMQ queue depth and archive volume free space.

## Check worker and queue

From the repository root:

```powershell
docker compose --env-file .env -f infra/docker-compose.microservices.yml ps reporting-archive-worker rabbitmq
docker compose --env-file .env -f infra/docker-compose.microservices.yml logs --tail=100 reporting-archive-worker
docker compose --env-file .env -f infra/docker-compose.microservices.yml exec rabbitmq rabbitmqctl list_queues name messages messages_ready messages_unacknowledged
```

The worker should remain running. A growing ready-message count indicates it is not keeping up or is unavailable. Do not delete or purge the archive queue to resolve backlog.

## Export a consistent archive snapshot

For a controlled backfill, first stop only the archive worker so the JSONL file is no longer being appended. Do not stop or remove the RabbitMQ or database volumes. Copy the archive from the named volume using a short-lived helper container:

```powershell
docker compose --env-file .env -f infra/docker-compose.microservices.yml stop reporting-archive-worker
docker run --rm -v <compose-project>_reporting-archive-data:/source:ro -v "${PWD}:/backup" alpine:3.20 sh -c "cp /source/events.jsonl /backup/events.jsonl"
```

Replace `<compose-project>` with the actual Docker Compose project prefix shown by `docker volume ls`. If the volume name is uncertain, inspect it first; do not guess. Store the exported archive in a protected backup location, calculate and retain a SHA-256 checksum, and then restart the worker:

```powershell
Get-FileHash .\events.jsonl -Algorithm SHA256
docker compose --env-file .env -f infra/docker-compose.microservices.yml start reporting-archive-worker
```

If a consistent snapshot cannot be obtained safely, use an approved filesystem/volume snapshot procedure instead. Never copy a live append-only file and assume it is a consistent complete archive.

## Import historical events into Reporting

Keep a verified backup of the Reporting database before importing. Copy the archive into the Reporting service container (or another approved path mounted read-only) and run a dry run first:

```bash
python manage.py import_reporting_event_archive /path/to/events.jsonl
```

Review the counts and any rejected records. The importer accepts only `sales.*`, `purchases.*`, and `inventory.*` events with a positive `payload.company_id` and timezone-aware ISO-8601 `occurred_at`. It preserves original UUIDs and timestamps, rejects conflicting duplicates, and is additive. Only after approval run:

```bash
python manage.py import_reporting_event_archive /path/to/events.jsonl --commit
```

Rerun the import if needed; exact duplicates are idempotent. Then reconcile report totals and event counts against an independently approved source. A successful import does not by itself prove that the archive contains all legacy history.

## Production readiness checklist

- [ ] Archive worker is healthy and monitored.
- [ ] RabbitMQ archive queue depth and disk usage have alerts.
- [ ] Archive volume has a tested off-host backup and restore procedure.
- [ ] Retention, rotation, encryption, access control, and storage sizing are approved.
- [ ] Archive snapshots are immutable, checksummed, and tied to a documented source/time range.
- [ ] Reporting database backup is verified before import.
- [ ] Dry-run counts, import results, and reconciliation evidence are retained.
- [ ] Historical gaps before queue binding are explicitly documented.
