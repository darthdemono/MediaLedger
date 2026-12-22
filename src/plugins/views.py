"""The plugin catalogue: what is installed on the server and what you allowed."""

from pathlib import Path

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from plugins import host
from plugins.manifest import Manifest, ManifestError


def catalogue(user):
    """Return every plugin folder under ML_PLUGIN_DIR with this user's grant."""
    root = Path(settings.ML_PLUGIN_DIR) if settings.ML_PLUGIN_DIR else None
    if root is None or not root.is_dir():
        return []
    rows = []
    for folder in sorted(p for p in root.iterdir() if p.is_dir()):
        try:
            manifest = Manifest(folder)
        except ManifestError as e:
            rows.append({"id": folder.name, "error": str(e)})
            continue
        rows.append(
            {
                "id": manifest.id,
                "version": manifest.version,
                "network": manifest.network,
                "credentials": manifest.credentials,
                "approved": bool(host.granted(user, manifest)),
            }
        )
    return rows


@login_required
def plugin_list(request):
    """Show the installed plugins. Approving and running stay on the command line."""
    context = {"rows": catalogue(request.user), "folder": settings.ML_PLUGIN_DIR}
    return render(request, "plugins/list.html", context)
