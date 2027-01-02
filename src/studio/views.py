"""HTTP endpoint for rendering Media Studio cards with the shared layout schema."""

import json

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_http_methods

from studio import export, layouts


@login_required
@require_http_methods(["GET", "POST"])
def render_card(request):
    """List registered Studio layouts (GET) or render one to PNG (POST)."""
    if request.method == "GET":
        return JsonResponse({"layouts": sorted(layouts.LAYOUTS)})
    if request.content_type and "application/json" in request.content_type:
        try:
            payload = json.loads(request.body or b"{}")
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({"error": "Invalid JSON body."}, status=400)
        if not isinstance(payload, dict):
            return JsonResponse({"error": "JSON body must be an object."}, status=400)
    else:
        payload = request.POST.dict()
    layout = str(payload.pop("layout", "comment") or "comment")
    if layout not in layouts.LAYOUTS:
        return JsonResponse({"error": "Unknown layout."}, status=400)
    try:
        image = layouts.render_layout(layout, request.user, payload)
    except ValueError:
        return JsonResponse({"error": "Invalid layout parameters."}, status=400)
    return HttpResponse(export.png_bytes(image), content_type="image/png")
