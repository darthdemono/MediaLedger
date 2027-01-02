"""The command line end of every page and button.

``ml web`` sends a request through the whole app as the user, so anything the
browser can do the shell can do, with the same checks and the same code. There
is no list of actions to keep up to date: ``ml routes`` reads the URL table.
"""

import json
from pathlib import Path

from django.conf import settings
from django.contrib.messages import get_messages
from django.test import Client
from django.urls import NoReverseMatch, URLPattern, URLResolver, get_resolver, reverse

from ledger import plans


def routes(text=""):
    """Return [name, path] of every page and action, filtered by a word."""
    found = []

    def walk(patterns, prefix, space):
        for entry in patterns:
            path = prefix + str(entry.pattern)
            if isinstance(entry, URLResolver):
                if entry.namespace != "admin":
                    name = f"{space}{entry.namespace}:" if entry.namespace else space
                    walk(entry.url_patterns, path, name)
            elif isinstance(entry, URLPattern) and entry.name:
                found.append([space + entry.name, "/" + path])

    walk(get_resolver().url_patterns, "", "")
    return sorted(row for row in found if text in row[0] or text in row[1])


def _target(name, args):
    """Turn a route name and its arguments, or a path, into the path to call."""
    if name.startswith("/"):
        return name
    try:
        return reverse(name, args=args)
    except NoReverseMatch as error:
        msg = f"{error}. See: ml routes {name}"
        raise plans.PlanError(msg, 3) from error


def _pairs(values):
    """Read repeated key=value options; a repeated key makes a list."""
    data = {}
    for value in values:
        key, separator, rest = value.partition("=")
        if not separator:
            msg = f"Expected key=value, got {value!r}"
            raise plans.PlanError(msg, 10)
        data.setdefault(key, []).append(rest)
    return data


def _host():
    hosts = [h for h in settings.ALLOWED_HOSTS if h != "*"]
    return hosts[0].lstrip(".") if hosts else "localhost"


def run(user, o):
    """Call one page or action as this user and describe the answer."""
    if not o["target"]:
        msg = "Give a route name or a path. See: ml routes"
        raise plans.PlanError(msg, 10)
    path = _target(o["target"], o["params"])
    data = _pairs(o["data"])
    client = Client(HTTP_HOST=_host())
    client.force_login(user)
    extra = {"secure": True}
    if o["post"] or o["data"] or o["file"]:
        handles = {}
        try:
            for name, values in _pairs(o["file"]).items():
                handles[name] = Path(values[-1]).open("rb")  # noqa: SIM115
            response = client.post(path, {**data, **handles}, **extra)
        except OSError as error:
            raise plans.PlanError(str(error), 3) from error
        finally:
            for handle in handles.values():
                handle.close()
    else:
        response = client.get(path, **extra)
    result = {
        "path": path,
        "status": response.status_code,
        "messages": [str(m) for m in get_messages(response.wsgi_request)],
    }
    if location := response.headers.get("Location"):
        result["redirect"] = location
    body = (
        b"".join(response.streaming_content) if response.streaming else response.content
    )
    kind = response.headers.get("Content-Type", "")
    if o["out"]:
        Path(o["out"]).write_bytes(body)
        result["file"] = o["out"]
    elif "json" in kind:
        result["body"] = json.loads(body or b"null")
    elif kind.startswith("text/"):
        result["body"] = body.decode(errors="replace")[: o["limit"]]
    else:
        result["bytes"] = len(body)  # a picture or a file: ask for it with --out
    client.logout()
    return result
