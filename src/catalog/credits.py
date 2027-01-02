"""Credits taken from provider details and the typed detail rows."""

from catalog import claims
from catalog.models import Credit
from catalog.normalize import fold_text

# provider "details" key to the role shown on creator pages
ROLES = {
    "director": "director",
    "created_by": "creator",
    "studios": "studio",
    "companies": "company",
    "author": "author",
    "authors": "author",
    "people": "creator",
    "actors": "actor",
    "cast": "actor",
    "writers": "writer",
    "cinematographers": "cinematographer",
    "composers": "composer",
    "producers": "producer",
}
CLAIM_FIELDS = ("country", "languages")
DETAIL_ROWS = (
    ("book", "authors", "author"),
    ("comic", "authors", "author"),
    ("boardgame", "designers", "designer"),
    ("visual_novel", "developers", "developer"),
)


def names(value):
    """Return the names in a string, a list of strings or a list of {name}."""
    if isinstance(value, str):
        value = value.split(",")
    if not isinstance(value, list | tuple):
        return []
    found = (v.get("name", "") if isinstance(v, dict) else v for v in value)
    return [n.strip()[:200] for n in found if isinstance(n, str) and n.strip()]


def record(work, details, source="provider"):
    """Add the credits and origin claims a provider knows about this work."""
    details = details or {}
    found = [
        (role, name)
        for source_key, role in ROLES.items()
        for name in names(details.get(source_key))
    ]
    for relation, field, role in DETAIL_ROWS:
        row = getattr(work, relation, None)
        found += [(role, name) for name in names(getattr(row, field, ""))]
    if found:
        Credit.objects.bulk_create(
            [
                Credit(work=work, name=name, key=fold_text(name)[:200], role=role)
                for role, name in found
            ],
            ignore_conflicts=True,
        )
    for field in CLAIM_FIELDS:
        val = names(details.get(field))
        if val:
            claims.record_provider_value(work, field, val, source)
