"""Who may see one user's entries and lists. Everything here fails closed.

No share row means private. An explicit share also narrows the older public pages,
so a work marked private leaves them.
"""

from django.contrib.auth import get_user_model
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from social import access
from social.models import Audience, EntryShare, FriendGroup, ListShare

ENTRY = EntryShare.Field.ENTRY
FIELDS = EntryShare.Field.values
RANK = {"private": 0, "group": 1, "friends": 2, "public": 3}


# What the owner may switch off for everyone but themselves (Settings > Public
# pages). Stored as the keys that are off, so a new key is public by default.
PUBLIC_SECTIONS = [
    ("home", _("Public home")),
    ("journal", _("Journal")),
    ("library", _("Library")),
    ("music", _("Music")),
    ("game", _("Games list and game pages")),
    ("media", _("Other media lists")),
    ("shared", _("Shared entries and lists")),
    ("feeds", _("Atom feeds")),
    ("llms", _("llms.txt")),
]
PUBLIC_FIELDS = [
    ("ratings", _("Ratings")),
    ("dates", _("Dates")),
    ("notes", _("Notes and reviews")),
    ("holdings", _("What you own")),
]
PUBLIC_KEYS = [key for key, _label in PUBLIC_SECTIONS + PUBLIC_FIELDS]


def publishes(owner, key, viewer=None):
    """Return True when this viewer may see a section or field of the owner."""
    own = viewer is not None and viewer.is_authenticated and viewer.pk == owner.pk
    return own or key not in owner.public_off


class Viewer:
    """What one viewer may see of one owner. Friendship is looked up once."""

    def __init__(self, owner, viewer):
        """Read the viewer's standing with the owner."""
        signed_in = viewer is not None and viewer.is_authenticated
        self.owner = owner
        self.own = signed_in and viewer.pk == owner.pk
        self.signed_in = signed_in
        self.friend = signed_in and viewer.pk in access.friend_ids(owner)
        self.groups = set()
        if self.friend:
            self.groups = set(
                FriendGroup.objects.filter(owner=owner, members=viewer).values_list(
                    "pk", flat=True
                )
            )

    def allows(self, audience, group_id=None):
        """Return True when this viewer is inside an audience."""
        if self.own:
            return True
        if audience == Audience.PUBLIC:
            # a private profile is never readable by strangers
            return self.friend or not self.owner.profile_private
        if audience == Audience.FRIENDS:
            return self.friend
        if audience == Audience.GROUP:
            return group_id in self.groups
        return False


def visible_fields(owner, viewer):
    """Return {work_id: set of fields} of the shared entries a viewer may see."""
    who = viewer if isinstance(viewer, Viewer) else Viewer(owner, viewer)
    rows = {}
    for share in EntryShare.objects.filter(user=owner):
        rows.setdefault(share.work_id, {})[share.field] = who.allows(
            share.audience, share.group_id
        )
    return {
        work_id: {f for f in FIELDS if fields.get(f, True)}
        for work_id, fields in rows.items()
        # the entry row is the gate: no row, or not allowed, shows nothing
        if fields.get(ENTRY)
    }


def hidden_works(owner, viewer, field=ENTRY):
    """Return work ids the owner explicitly kept from this viewer.

    For pages that were public before sharing existed: works without a share row
    stay as they were.
    """
    who = Viewer(owner, viewer)
    if who.own:
        return set()
    return {
        share.work_id
        for share in EntryShare.objects.filter(user=owner, field__in={ENTRY, field})
        if not who.allows(share.audience, share.group_id)
    }


def item_q(work_ids, prefix="item__"):
    """Match the tracker items of the works, their seasons and episodes included."""
    from catalog.models import Work  # noqa: PLC0415

    q = Q(pk__in=[])
    rows = Work.objects.filter(pk__in=work_ids, item__isnull=False).values_list(
        "item__source", "item__media_id", "item__media_type"
    )
    for source, media_id, media_type in rows:
        types = [media_type]
        if media_type == "tv":
            types += ["season", "episode"]
        q |= Q(
            **{
                f"{prefix}source": source,
                f"{prefix}media_id": media_id,
                f"{prefix}media_type__in": types,
            }
        )
    return q


def blank_words(owner, viewer, medias):
    """Empty the notes and ratings of entries the viewer may not read."""
    from app.models import Item  # noqa: PLC0415

    for key, name, empty in (("ratings", "score", None), ("notes", "notes", "")):
        if not publishes(owner, key, viewer):
            for media in medias:
                setattr(media, name, empty)
    if not publishes(owner, "dates", viewer):
        for media in medias:
            # TV and season dates are computed properties, so templates read a flag
            media.hide_dates = True

    for field, name, empty in (
        (EntryShare.Field.REVIEW, "notes", ""),
        (EntryShare.Field.RATING, "score", None),
    ):
        hidden = hidden_works(owner, viewer, field)
        if not hidden:
            continue
        silent = set(
            Item.objects.filter(item_q(hidden, prefix="")).values_list("id", flat=True)
        )
        for media in medias:
            if media.item_id in silent:
                setattr(media, name, empty)


def set_entry(user, work, field, audience, group_id=None):
    """Save or clear a share. An empty audience removes the row (private)."""
    if field not in FIELDS:
        msg = "Unknown field"
        raise access.Denied(msg)
    mine = EntryShare.objects.filter(user=user, work=work, field=field)
    if not audience:
        mine.delete()
        return
    EntryShare.objects.update_or_create(
        user=user,
        work=work,
        field=field,
        defaults=_audience(user, audience, group_id),
    )


def _audience(user, audience, group_id):
    if audience not in Audience.values:
        msg = "Unknown audience"
        raise access.Denied(msg)
    group = None
    if audience == Audience.GROUP:
        group = FriendGroup.objects.filter(owner=user, pk=group_id or 0).first()
        if group is None:
            msg = "No such group"
            raise access.Denied(msg)
    return {"audience": audience, "group": group}


def parse_choice(value):
    """Split a form value such as 'group:3' into (audience, group id)."""
    audience, _, group = str(value).partition(":")
    return audience, int(group) if group.isdigit() else None


def choices(user):
    """Return the (value, label) audiences a user can pick from."""
    groups = FriendGroup.objects.filter(owner=user).order_by("name")
    return [
        ("friends", "Friends"),
        *((f"group:{g.pk}", f"Group: {g.name}") for g in groups),
        ("public", "Public"),
    ]


def _value(share):
    if share is None:
        return ""
    if share.audience == Audience.GROUP:
        return f"group:{share.group_id}"
    return share.audience


def form_rows(user, work):
    """Return the three selects of the "who can see this" form."""
    mine = {s.field: s for s in EntryShare.objects.filter(user=user, work=work)}
    shared = choices(user)
    rows = []
    for field, label in EntryShare.Field.choices:
        if field == ENTRY:
            options = [("", "Only me"), *shared]
        else:
            options = [("", "Same as entry"), ("private", "Only me"), *shared]
        rows.append(
            {
                "field": field,
                "label": label,
                "choices": options,
                "value": _value(mine.get(field)),
            }
        )
    return rows


def list_form(user, custom_list):
    """Return the choices and current value of a list's sharing select."""
    share = ListShare.objects.filter(custom_list=custom_list).first()
    return {"choices": [("", "Only me"), *choices(user)], "value": _value(share)}


def set_list(user, custom_list, audience, group_id=None):
    """Owner only: choose who else may read a list."""
    if custom_list.owner_id != user.id:
        msg = "Only the owner can share a list"
        raise access.Denied(msg)
    if not audience or audience == Audience.PRIVATE:
        ListShare.objects.filter(custom_list=custom_list).delete()
        return
    ListShare.objects.update_or_create(
        custom_list=custom_list, defaults=_audience(user, audience, group_id)
    )


def visible_lists(owner, viewer):
    """Return the owner's shared lists a viewer may read."""
    who = Viewer(owner, viewer)
    shares = ListShare.objects.filter(custom_list__owner=owner).select_related(
        "custom_list"
    )
    return [s.custom_list for s in shares if who.allows(s.audience, s.group_id)]


def make_group(user, name):
    """Create a friend group."""
    name = name.strip()[:60]
    if not name:
        msg = "Name the group"
        raise access.Denied(msg)
    return FriendGroup.objects.get_or_create(owner=user, name=name)[0]


def set_group_member(user, group_id, username, *, add=True):
    """Add a friend to, or remove someone from, a group the user owns."""
    group = FriendGroup.objects.filter(owner=user, pk=group_id).first()
    other = get_user_model().objects.filter(username=username).first()
    if group is None or other is None:
        msg = "No such group or user"
        raise access.Denied(msg)
    if not add:
        group.members.remove(other)
    elif other.id in access.friend_ids(user):
        group.members.add(other)
    else:
        msg = "Only friends can be added"
        raise access.Denied(msg)


def delete_group(user, group_id):
    """Delete a group. Its shares lose the group, so nobody sees them."""
    FriendGroup.objects.filter(owner=user, pk=group_id).delete()
