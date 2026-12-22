"""What next, parity report and courses."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from catalog.models import Kind, Work
from ledger import parity, suggest
from ledger.models import Progress

MAX_UPLOAD = 5 * 1024 * 1024


@login_required
def what_next(request):
    """Suggest something unstarted that you want, planned or own."""
    kind = request.GET.get("kind", "")
    owned = request.GET.get("owned") == "1"
    context = {
        "rows": suggest.what_next(request.user, kind, owned_only=owned),
        "kinds": Kind.choices,
        "kind": kind,
        "owned": owned,
    }
    return render(request, "ledger/what_next.html", context)


@login_required
@require_http_methods(["GET", "POST"])
def parity_report(request):
    """Upload another service's export; list what is missing here. Nothing is saved."""
    report = None
    if request.method == "POST":
        upload = request.FILES.get("file")
        if upload is None or upload.size > MAX_UPLOAD:
            messages.error(request, "Choose an export file of at most 5 MB")
        else:
            try:
                report = parity.compare(request.user, upload.read())
            except ValueError as e:
                messages.error(request, str(e))
    return render(request, "ledger/parity.html", {"report": report})


@login_required
@require_http_methods(["GET", "POST"])
def courses(request):
    """List your courses and add one by title."""
    if request.method == "POST":
        title = request.POST.get("title", "").strip()[:200]
        if not title:
            messages.error(request, "A title is needed")
            return redirect("ml_courses")
        work = Work.objects.filter(
            kind=Kind.COURSE, title__iexact=title
        ).first() or Work.objects.create(kind=Kind.COURSE, title=title)
        Progress.objects.get_or_create(
            user=request.user,
            work=work,
            mode="default",
            defaults={"status": "Planning"},
        )
        return redirect("ml_work", work.id)
    rows = Progress.objects.filter(
        user=request.user, work__kind=Kind.COURSE
    ).select_related("work")
    return render(
        request, "ledger/courses.html", {"rows": rows.order_by("work__title")}
    )
