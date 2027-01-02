"""Letterboxd-style people, studios, origin, language, and decade statistics."""

from collections import Counter, defaultdict

from django.db.models import Q

from catalog.models import Credit, FieldClaim, Work
from ledger.models import Experience, Opinion, Progress

MIN_DECADE_YEAR = 1880
ROLES = (
    ("actor", "Most watched actors"),
    ("director", "Most watched directors"),
    ("writer", "Most watched writers"),
    ("cinematographer", "Most watched cinematographers"),
    ("composer", "Most watched composers"),
    ("studio", "Most watched studios"),
)


def _work_ids_for_user(user, start_date=None, end_date=None):
    """Return distinct catalog Work IDs consumed by ``user`` in the period.

    For all-time queries (both bounds ``None``), also include works marked
    ``Completed`` in ``Progress`` even when no ``ended_at`` date was recorded.
    """
    exp_qs = Experience.objects.filter(
        user=user,
        work_id__isnull=False,
        revoked_at__isnull=True,
        superseded_by__isnull=True,
    )
    if start_date is not None or end_date is not None:
        exp_qs = exp_qs.filter(ended_at__isnull=False)
        if start_date is not None:
            exp_qs = exp_qs.filter(ended_at__gte=start_date)
        if end_date is not None:
            exp_qs = exp_qs.filter(ended_at__lte=end_date)
        return set(exp_qs.values_list("work_id", flat=True).distinct())

    ids = set(exp_qs.values_list("work_id", flat=True).distinct())
    completed = Progress.objects.filter(
        user=user,
        status=Progress.Status.COMPLETED,
    ).values_list("work_id", flat=True)
    ids.update(completed)
    return ids


def _ratings_by_work(user, work_ids):
    """Return ``{work_id: float_rating_0_to_5}`` for standing user ratings."""
    if not work_ids:
        return {}
    return {
        wid: float(rating)
        for wid, rating in Opinion.objects.filter(
            user=user,
            experience__isnull=True,
            work_id__in=work_ids,
            rating__isnull=False,
        ).values_list("work_id", "rating")
    }


def _ranked(counts, rated, limit):
    rows = []
    for name, count in counts.most_common(limit):
        scores = rated.get(name) or []
        avg_10 = round((sum(scores) / len(scores)) * 2, 2) if scores else None
        rows.append(
            {
                "name": name,
                "count": count,
                "avg_score_10": avg_10,
                "rated_count": len(scores),
            }
        )
    return rows


def _role_sections(work_ids, ratings, limit):
    role_names = [r for r, _ in ROLES]
    counts = defaultdict(Counter)
    rated = defaultdict(lambda: defaultdict(list))
    seen = set()
    for work_id, role, name in Credit.objects.filter(
        work_id__in=work_ids, role__in=role_names
    ).values_list("work_id", "role", "name"):
        token = (work_id, role, name)
        if token in seen:
            continue
        seen.add(token)
        counts[role][name] += 1
        if work_id in ratings:
            rated[role][name].append(ratings[work_id])

    sections = []
    for role, label in ROLES:
        rows = _ranked(counts[role], rated[role], limit)
        if rows:
            sections.append({"role": role, "label": label, "rows": rows})
    return sections


def _origin_sections(work_ids, ratings, limit):
    counts = {"country": Counter(), "languages": Counter()}
    rated = {"country": defaultdict(list), "languages": defaultdict(list)}
    seen = set()
    for work_id, field, value in FieldClaim.objects.filter(
        Q(field="country") | Q(field="languages"),
        work_id__in=work_ids,
    ).values_list("work_id", "field", "value"):
        items = value if isinstance(value, list) else [value]
        for raw in items:
            label = str(raw or "").strip()
            if not label:
                continue
            token = (work_id, field, label)
            if token in seen:
                continue
            seen.add(token)
            counts[field][label] += 1
            if work_id in ratings:
                rated[field][label].append(ratings[work_id])

    return (
        _ranked(counts["country"], rated["country"], limit),
        _ranked(counts["languages"], rated["languages"], limit),
    )


def _decade_rows(work_ids):
    counts = Counter()
    for (release_date,) in Work.objects.filter(
        id__in=work_ids, first_release_date__isnull=False
    ).values_list("first_release_date"):
        if release_date and release_date.year >= MIN_DECADE_YEAR:
            counts[(release_date.year // 10) * 10] += 1

    peak = max(counts.values(), default=0)
    return [
        {
            "year": dec,
            "label": f"{dec}s",
            "count": counts[dec],
            "pct": round(counts[dec] / peak * 100) if peak else 0,
        }
        for dec in sorted(counts)
    ]


def build(user, start_date=None, end_date=None, limit=12):
    """Build people, studio, country, language, and decade stats for ``user``."""
    work_ids = _work_ids_for_user(user, start_date, end_date)
    if not work_ids:
        return {
            "total_works": 0,
            "roles": [],
            "countries": [],
            "languages": [],
            "decades": [],
            "has_any": False,
        }

    ratings = _ratings_by_work(user, work_ids)
    roles = _role_sections(work_ids, ratings, limit)
    countries, languages = _origin_sections(work_ids, ratings, limit)
    decades = _decade_rows(work_ids)

    return {
        "total_works": len(work_ids),
        "roles": roles,
        "countries": countries,
        "languages": languages,
        "decades": decades,
        "has_any": bool(roles or countries or languages or decades),
    }
