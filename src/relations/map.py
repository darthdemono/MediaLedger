"""A franchise as a watch order, a timeline of your dates and a graph."""

import datetime
from collections import defaultdict

from django.apps import apps
from django.db.models import Max
from django.utils import timezone

from app.models import Episode, MediaTypes
from catalog.models import Kind, Work
from ledger.models import Experience, Progress
from ownership import addons, standing
from relations.models import Franchise, FranchiseMembership, Relation

ORDERS = (
    ("release", "Release"),
    ("story", "Story (chronological)"),
    ("recommended", "Recommended"),
)
FIELDS = {"story": "story_order", "recommended": "rec_order"}
COL, ROW, NODE_W, NODE_H = 230, 46, 190, 30
TITLE = 28
DONE = ("Completed", "Finished")


def order(works, ranks=None):
    """Order by saved place, then first release date, undated last, then title."""
    ranks = ranks or {}
    return sorted(
        works,
        key=lambda w: (
            w.pk not in ranks,
            ranks.get(w.pk, 0),
            w.first_release_date is None,
            w.first_release_date or datetime.date.max,
            w.title,
        ),
    )


def subtree_ids(node):
    """Ids of a node and everything below it."""
    ids, frontier = {node.pk}, [node.pk]
    while frontier:
        frontier = list(
            Franchise.objects.filter(parent__in=frontier)
            .exclude(pk__in=ids)
            .values_list("pk", flat=True)
        )
        ids.update(frontier)
    return ids


def ranks(node_ids, mode):
    """Return {work_id: place} saved for a watch order inside these franchises."""
    field = FIELDS.get(mode)
    if not field:
        return {}
    rows = (
        FranchiseMembership.objects.filter(franchise__in=node_ids)
        .exclude(**{field: None})
        .order_by(f"-{field}")
    )
    return dict(rows.values_list("work_id", field))


def save_order(node_ids, mode, work_ids):
    """Store a hand-made order on every membership of the listed works."""
    field = FIELDS[mode]
    for place, work_id in enumerate(work_ids):
        FranchiseMembership.objects.filter(
            franchise__in=node_ids, work_id=work_id
        ).update(**{field: place})


def _finished(user, works):
    """Return {work_id: newest finish date} from the tracker and the log."""
    found = {}

    def note(work_id, when):
        if when and (work_id not in found or when > found[work_id]):
            found[work_id] = when

    by_type = {}
    for work in works:
        if work.item_id:
            by_type.setdefault(work.item.media_type, {})[work.item_id] = work.pk
    for media_type, ids in by_type.items():
        if media_type == MediaTypes.TV.value:
            rows = Episode.objects.filter(
                related_season__user=user,
                related_season__related_tv__item_id__in=ids,
            ).values_list("related_season__related_tv__item_id")
        elif media_type == MediaTypes.EPISODE.value:
            continue
        else:
            rows = (
                apps.get_model("app", media_type)
                .objects.filter(user=user, item_id__in=ids)
                .values_list("item_id")
            )
        for item_id, when in rows.annotate(last=Max("end_date")).order_by():
            note(ids[item_id], when)
    for work_id, when in Experience.objects.filter(
        user=user, work__in=works, revoked_at=None
    ).values_list("work_id", "ended_at"):
        note(work_id, when)
    return found


def next_in_order(works, done_ids):
    """Return the first released work, in the given order, not yet finished."""
    today = timezone.localdate()
    return next(
        (
            w
            for w in works
            if w.pk not in done_ids
            and not (w.first_release_date and w.first_release_date > today)
        ),
        None,
    )


def _done_ids(user, works):
    """Return ids marked finished in the ledger or on the tracker."""
    done = set(
        Progress.objects.filter(user=user, work__in=works, status__in=DONE).values_list(
            "work_id", flat=True
        )
    )
    by_type = {}
    for work in works:
        if work.item_id and work.item.media_type != MediaTypes.EPISODE.value:
            by_type.setdefault(work.item.media_type, {})[work.item_id] = work.pk
    for media_type, ids in by_type.items():
        rows = apps.get_model("app", media_type).objects.filter(
            user=user, item_id__in=ids, status__in=DONE
        )
        done.update(ids[pk] for pk in rows.values_list("item_id", flat=True))
    return done


def _closest_franchise(work):
    """Return the most specific franchise of a work: deepest, then smallest."""

    def rank(node):
        depth, up = 0, node.parent
        while up is not None and depth < 8:  # noqa: PLR2004 - a loop guard
            depth, up = depth + 1, up.parent
        return (-depth, node.members.count(), node.name)

    return min(
        Franchise.objects.filter(members__work=work).distinct(), key=rank, default=None
    )


def counted(works):
    """Entries that count towards completing a franchise.

    Unreleased works, soundtracks and add-ons of another entry are left out.
    """
    today = timezone.localdate()
    extra = addons.addon_ids(list(works))
    return [
        w
        for w in works
        if w.kind != Kind.ALBUM
        and w.pk not in extra
        and not (w.first_release_date and w.first_release_date > today)
    ]


def completion(user, work):
    """Return the closest franchise of a work and how much of it is done."""
    node = _closest_franchise(work)
    if node is None:
        return None
    works = counted(
        Work.objects.filter(franchises__franchise__in=subtree_ids(node))
        .select_related("item")
        .distinct()
    )
    if len(works) < 2:  # noqa: PLR2004 - one entry is not a set
        return None
    done = _done_ids(user, works)
    return {
        "franchise": node,
        "done": sum(w.pk in done for w in works),
        "total": len(works),
    }


def done_ids(user, works):
    """Return ids of works this user has finished, by ledger or tracker."""
    return _done_ids(user, list(works))


def finished_between(user, start, end):
    """Return franchises whose last missing entry was finished in the range."""
    children = defaultdict(list)
    for pk, parent in Franchise.objects.values_list("pk", "parent_id"):
        children[parent].append(pk)
    members = defaultdict(set)
    for node_id, work_id in FranchiseMembership.objects.values_list(
        "franchise_id", "work_id"
    ):
        members[node_id].add(work_id)
    works = list(
        Work.objects.filter(pk__in=set().union(*members.values())).select_related(
            "item"
        )
    )
    keep = {w.pk for w in counted(works)}
    done = _done_ids(user, works)
    dates = _finished(user, works)

    def below(pk, seen):
        if pk in seen:
            return set()
        seen.add(pk)
        found = set(members.get(pk, ()))
        for child in children.get(pk, ()):
            found |= below(child, seen)
        return found

    found = []
    for node in Franchise.objects.order_by("name"):
        ids = below(node.pk, set()) & keep
        if len(ids) < 2 or not ids <= done:  # noqa: PLR2004 - one is not a set
            continue
        # one undated entry and the day the set was completed is unknown
        if ids <= dates.keys() and start <= max(dates[i] for i in ids) < end:
            found.append(node)
    return found


def next_after(user, work):
    """Return the entry to follow a finished work, with what you hold of it.

    None when the work is not finished, not in a franchise or nothing is left.
    Release order; soundtracks are not an entry to move on to.
    """
    node = _closest_franchise(work)
    if node is None:
        return None
    works = order(
        Work.objects.filter(franchises__franchise__in=subtree_ids(node))
        .select_related("item")
        .distinct()
    )
    done = _done_ids(user, works)
    if work.pk not in done:
        return None
    found = next_in_order([w for w in works if w.kind != Kind.ALBUM], done)
    if found is None:
        return None
    held = standing.on_hand(user, [found.pk]).get(found.pk, "")
    return {"work": found, "held": held}


def timeline(user, works):
    """Return the works you finished, oldest first, with the date."""
    dates = _finished(user, works)
    rows = [{"work": w, "date": dates[w.pk]} for w in works if w.pk in dates]
    return sorted(rows, key=lambda r: r["date"])


def graph(works):
    """Lay works out by kind (columns) in the given order and join related ones."""
    columns = sorted({w.kind for w in works})
    rows = dict.fromkeys(columns, 0)
    nodes = {}
    for work in works:
        nodes[work.pk] = {
            "work": work,
            "x": columns.index(work.kind) * COL + 5,
            "y": rows[work.kind] * ROW + 5,
            "label": work.title
            if len(work.title) <= TITLE
            else work.title[: TITLE - 2] + "..",
        }
        rows[work.kind] += 1
    edges = []
    for edge in Relation.objects.filter(from_work__in=nodes, to_work__in=nodes).exclude(
        status="rejected"
    ):
        a, b = nodes[edge.from_work_id], nodes[edge.to_work_id]
        left, right = sorted((a, b), key=lambda n: n["x"])
        same = a["x"] == b["x"]
        x1 = left["x"] + NODE_W
        x2 = right["x"] + NODE_W if same else right["x"]
        y1, y2 = left["y"] + NODE_H / 2, right["y"] + NODE_H / 2
        bend = 30 if same else (x2 - x1) / 2
        second = x2 + bend if same else x2 - bend
        edges.append(
            {
                "path": f"M{x1} {y1} C{x1 + bend} {y1} {second} {y2} {x2} {y2}",
                "title": f"{a['work'].title}: {edge.get_type_display()} of "
                f"{b['work'].title}",
            }
        )
    if not edges:
        return None
    return {
        "nodes": list(nodes.values()),
        "edges": edges,
        "width": len(columns) * COL,
        "height": max(rows.values()) * ROW + 10,
    }
