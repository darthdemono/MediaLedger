"""Background job: pull new Last.fm scrobbles."""

from django.conf import settings
from django.db.models import Max

from config.jobs import shared_task
from listens import koito, relay
from listens.importers import import_koito, sync_lastfm
from listens.models import Listen
from users.models import User


@shared_task(name="Sync Last.fm")
def sync_lastfm_job():
    """Fetch scrobbles newer than the newest Last.fm one already stored."""
    user = User.objects.order_by("id").first()
    if user is None:
        return None
    newest = Listen.objects.filter(user=user, sources__source="lastfm").aggregate(
        t=Max("listened_at")
    )["t"]
    since = int(newest.timestamp()) + 1 if newest else None
    return sync_lastfm(user, settings.LASTFM_API_KEY, settings.LASTFM_USER, since)


@shared_task(name="Sync Navidrome listens")
def sync_navidrome_job():
    """Read new plays from Navidrome's own database (mounted read-only)."""
    user = User.objects.order_by("id").first()
    if user is None or not settings.ML_NAVIDROME_DB:
        return None
    return import_koito(user, koito.read_path(settings.ML_NAVIDROME_DB))


@shared_task(name="Sync ListenBrainz")
def sync_listenbrainz_job():
    """Fetch ListenBrainz listens newer than the newest one already stored."""
    user = User.objects.order_by("id").first()
    if user is None:
        return None
    newest = Listen.objects.filter(user=user, sources__source="listenbrainz").aggregate(
        t=Max("listened_at")
    )["t"]
    since = int(newest.timestamp()) if newest else None
    return relay.sync(
        user, settings.LISTENBRAINZ_USER, settings.LISTENBRAINZ_TOKEN, since
    )
