"""Bulk edit: choose, preview, apply, undo. The same operations as the MCP tools."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from catalog.models import Kind
from ledger import plans
from ledger.models import Plan, Progress

PREVIEW_ROWS = 200


def _selector(post):
    terms = []
    for key in ("kind", "status"):
        value = post.get(key, "")
        if value:
            # "In progress" has a space; the selector splits on spaces
            terms.append(f"{key}={value.replace(' ', '_')}")
    terms += [f"title~{word}" for word in post.get("title", "").split()]
    return " ".join(terms)


@login_required
def bulk(request):
    """Show the form, the preview of a plan and the last plans."""
    user = request.user
    if request.method == "POST":
        assignments = {
            key: request.POST[f"set_{key}"]
            for key in plans.FIELDS
            if request.POST.get(f"set_{key}")
        }
        plans.sync(user)
        try:
            plan = plans.make_plan(
                user,
                _selector(request.POST),
                plans.parse_assignments([f"{k}={v}" for k, v in assignments.items()]),
            )
        except plans.PlanError as e:
            messages.error(request, str(e))
            return redirect("ml_bulk")
        return redirect(f"{request.path}?plan={plan.pk}")
    plan_id = request.GET.get("plan", "")
    plan = get_object_or_404(Plan, pk=plan_id, user=user) if plan_id.isdigit() else None
    return render(
        request,
        "ledger/bulk.html",
        {
            "plan": plan,
            "preview": plan.changes[:PREVIEW_ROWS] if plan else [],
            "needs_yes": plan and len(plan.changes) > plans.CONFIRM_ABOVE,
            "recent": Plan.objects.filter(user=user).order_by("-created_at")[:10],
            "kinds": Kind.choices,
            "statuses": Progress.Status.choices,
            "audiences": plans.AUDIENCES,
            "ratings": [str(n / 2) for n in range(1, 11)],
        },
    )


@login_required
@require_POST
def bulk_run(request, plan_id, action):
    """Apply or undo one of my plans."""
    plan = get_object_or_404(Plan, pk=plan_id, user=request.user)
    try:
        if action == "apply":
            plans.apply_plan(plan, confirmed=bool(request.POST.get("confirm")))
            messages.success(request, f"Applied {len(plan.changes)} changes.")
        elif action == "undo":
            plans.undo_plan(plan)
            messages.success(request, "Undone.")
    except plans.PlanError as e:
        messages.error(request, str(e))
    return redirect(f"/ml/bulk/?plan={plan.pk}")
