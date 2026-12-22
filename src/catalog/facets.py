"""One facet declaration per medium: sidebar sub-entries and list filters."""

from dataclasses import dataclass

from django.db.models import Q

from app import anime_format
from catalog import taxonomy
from catalog.models import ComicDetail


@dataclass(frozen=True)
class Facet:
    """One facet: its address key, its values and how a value filters a list."""

    key: str
    label: str
    choices: tuple  # (value, label)
    query: object  # value -> Q on a media list
    sidebar: str = ""  # sidebar entry label with {}, empty for none


def _field(path):
    return lambda value: Q(**{path: value})


def _comic(name, sidebar=""):
    field = ComicDetail._meta.get_field(name)
    return Facet(
        name,
        str(field.verbose_name).capitalize(),
        tuple((v, label) for v, label in field.choices if v),
        _field(f"item__work__comic__{name}"),
        sidebar,
    )


_COMICS = (
    _comic("origin", sidebar="{}"),
    _comic("format"),
    _comic("demographic"),
    _comic("publication_status"),
    _comic("reading_direction"),
)

# Movies, shows and games have none yet (games filter by system on their own).
DECLARED = {
    "anime": (
        Facet(
            "kind",
            "Format",
            tuple(anime_format.KINDS),
            anime_format.kind_q,
            "Anime {}",
        ),
    ),
    "comic": _COMICS,
    "manga": _COMICS[1:],  # origin is manga by definition
    "book": (
        Facet(
            "category",
            "Category",
            tuple((name, name) for name in taxonomy.names()),
            _field("item__work__book__category"),
        ),
        Facet(
            "audiobook",
            "Audiobook",
            (("yes", "Audiobooks"),),
            lambda _value: Q(item__work__book__audiobook=True),
            "{}",
        ),
    ),
}


def declared(media_type):
    """Return the facets of one medium."""
    return DECLARED.get(media_type, ())


def apply(media_type, params, queryset):
    """Filter by the facets named in params. Returns (queryset, active values)."""
    active = {}
    for facet in declared(media_type):
        value = params.get(facet.key, "")
        if value in dict(facet.choices):
            queryset = queryset.filter(facet.query(value))
            active[facet.key] = value
    return queryset, active
