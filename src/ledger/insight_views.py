"""Rewind and taste profile pages."""

from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render
from django.utils import timezone

from ledger import insight


@login_required
def rewind(request, year=None):
    """Show a year across every medium; ?download saves it as one static page."""
    year = year or timezone.localdate().year
    if not 1 <= year < 9999:  # noqa: PLR2004
        raise Http404
    data = insight.rewind(request.user, year)
    context = {"year": year, "data": data, "previous": year - 1, "next": year + 1}
    if data and "download" in request.GET:
        # No request: the file must carry no menu, links or token of the session.
        response = render(None, "ledger/rewind_share.html", context)
        response["Content-Disposition"] = f'attachment; filename="rewind-{year}.html"'
        return response
    return render(request, "ledger/rewind.html", context)


@login_required
def taste(request):
    """Show what you rate highest."""
    return render(request, "ledger/taste.html", {"groups": insight.taste(request.user)})
