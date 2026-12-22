"""The plugin catalogue: what is installed on the server and what you allowed."""

from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.views.decorators.http import require_http_methods

from plugins import host, install, signing
from plugins.manifest import Manifest, ManifestError


def catalogue(user):
    """Return every plugin folder under ML_PLUGIN_DIR with this user's grant."""
    root = Path(settings.ML_PLUGIN_DIR) if settings.ML_PLUGIN_DIR else None
    if root is None or not root.is_dir():
        return []
    rows = []
    for folder in sorted(
        p for p in root.iterdir() if p.is_dir() and not p.name.startswith(".")
    ):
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
                "signed": signing.verify(folder, settings.ML_PLUGIN_KEYS),
            }
        )
    return rows


@login_required
@require_http_methods(["GET", "POST"])
def plugin_list(request):
    """Show the installed plugins; an administrator can install a signed one.

    Approving and running stay on the command line.
    """
    if request.method == "POST":
        if not request.user.is_superuser:
            messages.error(request, "Only an administrator can install plugins.")
        else:
            try:
                url = request.POST.get("url", "").strip()
                manifest = install.install_zip(install.download(url))
            except install.InstallError as e:
                messages.error(request, f"Not installed: {e}")
            else:
                messages.success(
                    request, f"Installed {manifest.id} {manifest.version}."
                )
        return redirect("ml_plugins")
    context = {"rows": catalogue(request.user), "folder": settings.ML_PLUGIN_DIR}
    return render(request, "plugins/list.html", context)
