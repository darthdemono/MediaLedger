"""Background jobs for the ledger."""

from django.conf import settings

from config.jobs import shared_task
from ledger import backup


@shared_task(name="Backup")
def run_backup():
    """Write a backup when a backup directory is configured."""
    if not settings.ML_BACKUP_DIR:
        return None
    return str(backup.make_backup())


@shared_task(name="Sync ledger")
def sync_ledger():
    """Copy Yamtrack rows into the catalog and ledger (idempotent)."""
    from ledger import backfill  # noqa: PLC0415

    return backfill.run()
