"""Turn the credentials on a request into a Caller (user, scopes and key)."""

import hmac
import logging

from django.conf import settings

from apikeys.models import KEY_PREFIX, ApiKey
from apikeys.scopes import CALENDAR_SCOPE, LEGACY_SCOPES, Caller
from users.models import User

logger = logging.getLogger(__name__)

AUTH_SCHEMES = ("token", "bearer")
KEY_HEADER = "X-API-Key"


def credential(request):
    """Return the Token, Bearer or X-API-Key credential, or None."""
    header = request.headers.get("Authorization", "")
    parts = header.split()
    if len(parts) == 2 and parts[0].lower() in AUTH_SCHEMES:  # noqa: PLR2004
        return parts[1]
    return request.headers.get(KEY_HEADER, "").strip() or None


def _auth_failure_reason(request):
    """Return a non-secret reason code explaining why request failed API auth."""
    header = request.headers.get("Authorization", "").strip()
    api_key_header = request.headers.get(KEY_HEADER, "").strip()
    if not header and not api_key_header:
        return "missing_header"
    if header:
        parts = header.split()
        if len(parts) != 2 or parts[0].lower() not in AUTH_SCHEMES:  # noqa: PLR2004
            scheme = parts[0].lower()[:16] if parts else "empty"
            return f"bad_scheme:{scheme}"
        raw = parts[1]
    else:
        raw = api_key_header
    if raw.startswith(KEY_PREFIX):
        return "invalid_or_revoked_key"
    if not settings.ML_LEGACY_TOKEN:
        return "non_mlk_key_legacy_disabled"
    return "invalid_legacy_token"


def resolve(request):
    """Return the Caller for valid credentials on request, or None."""
    raw = credential(request)
    return resolve_key(raw) if raw else None


def log_auth_failure(request):
    """Log why API authentication failed without ever logging credentials."""
    logger.warning(
        "API auth failed: reason=%s method=%s path=%s ua=%s",
        _auth_failure_reason(request),
        request.method,
        request.path,
        request.headers.get("User-Agent", "")[:60],
    )


def resolve_key(raw):
    """Return the Caller for a raw credential string, or None."""
    if not raw:
        return None
    if raw.startswith(KEY_PREFIX):
        key = ApiKey.verify(raw)
        if key is None or CALENDAR_SCOPE in key.scopes:
            return None
        key.touch()
        return Caller(key.user, list(key.scopes), key)
    # The old User.token sits in webhook URLs, so it opens only the webhooks.
    # ML_LEGACY_TOKEN turns its old all-scope use back on while clients move.
    if not settings.ML_LEGACY_TOKEN:
        return None
    user = User.objects.filter(token=raw).first()
    if user is None or not hmac.compare_digest(user.token, raw):
        return None
    return Caller(user, list(LEGACY_SCOPES), None)


def webhook_user(raw):
    """Return the user a webhook URL belongs to, or None.

    Accepts a key with the webhook:write scope, or the older User.token.
    """
    if raw.startswith(KEY_PREFIX):
        key = ApiKey.verify(raw)
        if key is None or "webhook:write" not in key.scopes:
            return None
        key.touch()
        return key.user if key.user.is_active else None
    user = User.objects.filter(token=raw, is_active=True).first()
    if user is None or not hmac.compare_digest(user.token, raw):
        return None
    return user


def calendar_user(raw):
    """Return the owner of a calendar feed key, or None for anything else."""
    key = ApiKey.verify(raw)
    if key is None or key.scopes != [CALENDAR_SCOPE] or not key.user.is_active:
        return None
    key.touch()
    return key.user
