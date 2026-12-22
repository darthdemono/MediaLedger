"""Background jobs for sports."""

from config.jobs import shared_task


@shared_task(name="Sync fixtures")
def sync_fixtures():
    """Pull fixtures and results for followed leagues and teams."""
    from sports import fixtures  # noqa: PLC0415

    return fixtures.sync()
