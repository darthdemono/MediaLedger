"""Turn the credentials on a request into a Caller (user, scopes and key)."""

import hmac

from apikeys.models import KEY_PREFIX, ApiKey
from apikeys.scopes import CALENDAR_SCOPE, LEGACY_SCOPES, Caller
from users.models import User

AUTH_SCHEMES = ("Token", "Bearer")
KEY_HEADER = "X-API-Key"


def credential(request):
    """Return the Token, Bearer or X-API-Key credential, or None."""
    parts = request.headers.get("Authorization", "").split()
    if len(parts) == 2 and parts[0] in AUTH_SCHEMES:  # noqa: PLR2004
        return parts[1]
    return request.headers.get(KEY_HEADER, "").strip() or None


def resolve(request):
    """Return the Caller for valid credentials on request, or None."""
    raw = credential(request)
    return resolve_key(raw) if raw else None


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
    # Legacy User.token: no prefix, all scopes except keys:manage.
    user = User.objects.filter(token=raw).first()
    if user is None or not hmac.compare_digest(user.token, raw):
        return None
    return Caller(user, list(LEGACY_SCOPES), None)


def calendar_user(raw):
    """Return the owner of a calendar feed key, or None for anything else."""
    key = ApiKey.verify(raw)
    if key is None or key.scopes != [CALENDAR_SCOPE] or not key.user.is_active:
        return None
    key.touch()
    return key.user
