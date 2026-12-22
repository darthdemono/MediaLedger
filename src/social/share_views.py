"""Sharing pages: choose who sees what, and the read-only pages and feeds of it.

Every page here is built from social.privacy, which fails closed. A visitor who may
see nothing gets the same 404 as for a user who does not exist.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required, login_required
from django.contrib.auth.models import AnonymousUser
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.feedgenerator import Atom1Feed
from django.views.decorators.http import require_GET, require_POST

from catalog.models import Work
from ledger.models import Opinion, Progress
from lists.models import CustomList
from social import access, privacy
from users.models import User

FEED_SIZE = 50


def _entries(owner, viewer, work_ids=None):
    """Return the entries a viewer may see, newest first, hidden fields left out."""
    shown = privacy.visible_fields(owner, viewer)
    if work_ids is not None:
        shown = {k: v for k, v in shown.items() if k in work_ids}
    opinions = {
        o.work_id: o
        for o in Opinion.objects.filter(user=owner, work_id__in=shown, experience=None)
    }
    status = dict(
        Progress.objects.filter(user=owner, work_id__in=shown)
        .order_by("updated_at")
        .values_list("work_id", "status")
    )
    ratings = privacy.publishes(owner, "ratings", viewer)
    notes = privacy.publishes(owner, "notes", viewer)
    rows = []
    for work in Work.objects.filter(pk__in=shown).select_related("item"):
        opinion, fields = opinions.get(work.pk), shown[work.pk]
        rows.append(
            {
                "work": work,
                "status": status.get(work.pk, ""),
                "rating": opinion.rating
                if opinion and "rating" in fields and ratings
                else None,
                "review": opinion.review_md
                if opinion and "review" in fields and notes
                else "",
                "spoiler": bool(opinion and opinion.spoiler),
                "when": opinion.updated_at if opinion else work.created_at,
            }
        )
    return sorted(rows, key=lambda r: r["when"], reverse=True)


def _owner(username, section, viewer=None):
    """Return the user, or 404 when they switched this section off for the viewer."""
    owner = get_object_or_404(User, username=username, is_active=True)
    if not privacy.publishes(owner, section, viewer):
        raise Http404
    return owner


def _has_feed(owner):
    """Return True when feeds and sharing are on, since a feed carries shares."""
    return privacy.publishes(owner, "feeds") and privacy.publishes(owner, "shared")


def _feed_owner(username):
    """Feed readers are strangers: 404 unless feeds and sharing are both on."""
    owner = _owner(username, "feeds")
    if not _has_feed(owner):
        raise Http404
    return owner


@login_not_required
@require_GET
def shared(request, username):
    """Everything of one person that you may see."""
    owner = _owner(username, "shared", request.user)
    entries = _entries(owner, request.user)
    lists = privacy.visible_lists(owner, request.user)
    if not entries and not lists and request.user != owner:
        raise Http404
    return render(
        request,
        "social/shared.html",
        {
            "owner": owner,
            "entries": entries,
            "lists": lists,
            "has_feed": _has_feed(owner)
            and bool(privacy.visible_fields(owner, AnonymousUser())),
        },
    )


@login_not_required
@require_GET
def shared_work(request, username, work_id):
    """One shared entry."""
    owner = _owner(username, "shared", request.user)
    entries = _entries(owner, request.user, {work_id})
    if not entries:
        raise Http404
    return render(
        request,
        "social/shared.html",
        {"owner": owner, "entries": entries, "lists": [], "single": True},
    )


@login_not_required
@require_GET
def shared_list(request, username, list_id):
    """Show a list somebody shared, as titles and covers."""
    owner = _owner(username, "shared", request.user)
    custom_list, items = _list_items(owner, request.user, list_id)
    return render(
        request,
        "social/shared_list.html",
        {
            "owner": owner,
            "custom_list": custom_list,
            "items": items,
            "has_feed": _has_feed(owner),
            "show_notes": privacy.publishes(owner, "notes", request.user),
        },
    )


def _list_items(owner, viewer, list_id):
    found = [c for c in privacy.visible_lists(owner, viewer) if c.pk == list_id]
    if not found:
        raise Http404
    hidden = privacy.item_q(privacy.hidden_works(owner, viewer), prefix="")
    return found[0], found[0].items.exclude(hidden).order_by(
        "customlistitem__list_item_id"
    )


def _atom(request, title, link, rows):
    """Render rows of (title, path, text, when) as an Atom feed."""
    feed = Atom1Feed(
        title=title, link=request.build_absolute_uri(link), description=title
    )
    for name, path, text, when in rows:
        url = request.build_absolute_uri(path)
        feed.add_item(
            title=name,
            link=url,
            description=text,
            unique_id=url,
            updateddate=when,
        )
    response = HttpResponse(content_type=feed.content_type)
    feed.write(response, "utf-8")
    return response


@login_not_required
@require_GET
def feed(request, username):
    """Atom feed of the public entries. Feed readers are strangers."""
    owner = _feed_owner(username)
    dates = privacy.publishes(owner, "dates")
    entries = _entries(owner, AnonymousUser())[:FEED_SIZE]
    if not entries:
        raise Http404
    rows = [
        (
            e["work"].title,
            reverse("ml_shared_work", args=[owner.username, e["work"].pk]),
            "" if e["spoiler"] else e["review"],
            e["when"] if dates else None,
        )
        for e in entries
    ]
    link = reverse("ml_shared", args=[owner.username])
    return _atom(request, f"{owner.username} on MediaLedger", link, rows)


@login_not_required
@require_GET
def list_feed(request, username, list_id):
    """Atom feed of a public list."""
    owner = _feed_owner(username)
    custom_list, items = _list_items(owner, AnonymousUser(), list_id)
    link = reverse("ml_shared_list", args=[owner.username, list_id])
    added = dict(custom_list.customlistitem_set.values_list("item_id", "date_added"))
    if not privacy.publishes(owner, "dates"):
        added = {}
    rows = [
        (i.title, f"{link}#item-{i.pk}", "", added.get(i.pk)) for i in items[:FEED_SIZE]
    ]
    return _atom(request, f"{custom_list.name} by {owner.username}", link, rows)


def _back(request, fallback):
    target = request.POST.get("next", "")
    if target.startswith("/") and not target.startswith("//"):
        return redirect(target)
    return redirect(fallback)


@login_required
@require_POST
def set_visibility(request, work_id):
    """Save who sees my entry, rating and words on a work."""
    work = get_object_or_404(Work, pk=work_id)
    try:
        for field in privacy.FIELDS:
            if field in request.POST:
                audience, group = privacy.parse_choice(request.POST[field])
                privacy.set_entry(request.user, work, field, audience, group)
        messages.success(request, "Sharing saved.")
    except access.Denied as e:
        messages.error(request, str(e))
    return redirect("ml_work", work_id)


@login_required
@require_POST
def set_list_visibility(request, list_id):
    """Save who may read my list."""
    custom_list = get_object_or_404(CustomList, pk=list_id, owner=request.user)
    audience, group = privacy.parse_choice(request.POST.get("audience", ""))
    try:
        privacy.set_list(request.user, custom_list, audience, group)
    except access.Denied as e:
        messages.error(request, str(e))
    return redirect("list_detail", list_id)


@login_required
@require_POST
def groups(request):
    """Create or delete a friend group, or change who is in it."""
    user, post = request.user, request.POST
    gid = post.get("group", "")
    gid = int(gid) if gid.isdigit() else 0
    try:
        if post.get("action") == "create":
            privacy.make_group(user, post.get("name", ""))
        elif post.get("action") == "delete":
            privacy.delete_group(user, gid)
        elif post.get("action") in ("add", "remove"):
            privacy.set_group_member(
                user, gid, post.get("username", ""), add=post["action"] == "add"
            )
    except access.Denied as e:
        messages.error(request, str(e))
    return _back(request, "ml_social")
