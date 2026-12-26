"""Where an item stands for a user: engagement, plan, and what is held.

One place computes it, so every page says the same thing. Library means what you
hold now: active store entitlements and copies not yet disposed of. A server only
makes something available; it is not ownership.
"""

from django.apps import apps

from catalog.models import Work
from ledger.models import Progress
from ownership.models import Availability, Entitlement, Possession


def held_by_work(user, work_ids):
    """Return {work_id: [labels]} for what the user holds now."""
    out = {}
    entitlements = Entitlement.objects.filter(
        user=user, work_id__in=work_ids, status=Entitlement.Status.ACTIVE
    )
    for row in entitlements:
        out.setdefault(row.work_id, []).append(row.store)
    copies = Possession.objects.filter(
        user=user, work_id__in=work_ids, disposed_on__isnull=True
    )
    for row in copies:
        out.setdefault(row.work_id, []).append(row.form)
    return out


def held_by_item(user, item_ids):
    """Return {item_id: [labels]} for list entries, by their catalog item."""
    works = dict(Work.objects.filter(item_id__in=item_ids).values_list("id", "item_id"))
    held = held_by_work(user, list(works))
    return {works[work_id]: sorted(set(labels)) for work_id, labels in held.items()}


def available_by_work(user, work_ids):
    """Return {work_id: [systems]} for what a media server has."""
    out = {}
    rows = Availability.objects.filter(user=user, work_id__in=work_ids)
    for row in rows:
        out.setdefault(row.work_id, []).append(row.system)
    return out


def on_hand(user, work_ids):
    """Return {work_id: "on Jellyfin, owned on Steam"}: what you can start now.

    For your own pages only: hidden entries count.
    """
    out = {}
    for work_id, systems in available_by_work(user, work_ids).items():
        out[work_id] = [f"on {s.title()}" for s in sorted(set(systems))]
    held = held_by_work(user, work_ids)
    stores = set(
        Entitlement.objects.filter(user=user, work_id__in=work_ids).values_list(
            "store", flat=True
        )
    )
    for work_id, labels in held.items():
        out.setdefault(work_id, []).extend(
            f"owned on {name.title()}"
            if name in stores and name != "local"
            else "owned"
            for name in sorted(set(labels))
        )
    return {k: ", ".join(dict.fromkeys(v)) for k, v in out.items()}


def on_hand_by_item(user, items):
    """on_hand for list items, keyed by item id; a season counts as its show."""
    keys = {
        item.pk: (
            item.source,
            "tv" if item.media_type == "season" else item.media_type,
            item.media_id,
        )
        for item in items
    }
    rows = Work.objects.filter(
        item__media_id__in=[key[2] for key in keys.values()],
        item__season_number=None,
        item__episode_number=None,
    ).values_list("item__source", "item__media_type", "item__media_id", "id")
    works = {tuple(row[:3]): row[3] for row in rows}
    labels = on_hand(user, list(works.values()))
    return {
        pk: labels[works[key]] for pk, key in keys.items() if works.get(key) in labels
    }


def library_work_ids(user):
    """Return ids of works the user holds now (the Library)."""
    entitled = Entitlement.objects.filter(
        user=user, status=Entitlement.Status.ACTIVE
    ).values_list("work_id", flat=True)
    copies = Possession.objects.filter(user=user, disposed_on__isnull=True).values_list(
        "work_id", flat=True
    )
    return set(entitled) | set(copies)


def engagement(user, work):
    """Return the user's list status for a work, or None when not on a list."""
    row = Progress.objects.filter(user=user, work=work, mode="default").first()
    if row:
        return row.status
    item = work.item
    if item is None:
        return None
    model = apps.get_model("app", item.media_type.replace("_", "").capitalize())
    legacy = model.objects.filter(item=item, user=user).first()
    return legacy.status if legacy else None


def standing(user, work):
    """Return {engagement, planned, held, available} for one work."""
    from social.wants import is_wanted  # noqa: PLC0415  (avoids an import cycle)

    return {
        "engagement": engagement(user, work),
        "planned": is_wanted(user, work),
        "held": held_by_work(user, [work.id]).get(work.id, []),
        "available": available_by_work(user, [work.id]).get(work.id, []),
    }
