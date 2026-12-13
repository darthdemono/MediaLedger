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
