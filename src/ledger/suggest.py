"""What next: things you want, planned or own and have not started."""

from catalog.models import Kind, Work
from ledger import insight
from ledger.models import Experience, Progress
from ownership.models import Entitlement, Possession
from social import wants

TOP = 30


def what_next(user, kind="", *, owned_only=False):
    """Rank unstarted works by how you rate their medium and facets.

    No streaks or nagging: a wanted work sorts above a merely owned one.
    """
    wanted = set(wants.wanted(user).values_list("work_id", flat=True))
    planned = set(
        Progress.objects.filter(
            user=user, status__in=wants.LEGACY_STATUSES
        ).values_list("work_id", flat=True)
    )
    owned = set(
        Entitlement.objects.filter(user=user, hidden=False).values_list(
            "work_id", flat=True
        )
    ) | set(
        Possession.objects.filter(user=user, disposed_on__isnull=True).values_list(
            "work_id", flat=True
        )
    )
    started = set(
        Progress.objects.filter(user=user)
        .exclude(status__in=wants.LEGACY_STATUSES)
        .values_list("work_id", flat=True)
    ) | set(
        Experience.objects.filter(user=user, revoked_at=None).values_list(
            "work_id", flat=True
        )
    )
    pool = (wanted | planned | owned) - started
    if owned_only:
        pool &= owned
    works = Work.objects.filter(pk__in=pool).select_related("item")
    if kind in Kind.values:
        works = works.filter(kind=kind)
    averages = {
        group["name"]: {row["label"]: row["average"] for row in group["rows"]}
        for group in insight.taste(user)
    }
    rows = []
    for work in works:
        label = work.get_kind_display()
        scores = [averages.get("Facets", {}).get(str(f)) for f in work.facets or []] + [
            averages.get("Media", {}).get(label)
        ]
        scores = [s for s in scores if s is not None]
        why = []
        if work.pk in wanted:
            why.append("on your wants")
        elif work.pk in planned:
            why.append("planned")
        if work.pk in owned:
            why.append("owned")
        score = sum(scores) / len(scores) if scores else 0
        if scores:
            why.append(f"you rate this kind {score:.1f} of 5")
        rows.append((work.pk in wanted, score, work, ", ".join(why)))
    rows.sort(key=lambda r: (-r[0], -r[1], r[2].title))
    return [{"work": work, "why": why} for _, _, work, why in rows[:TOP]]
