"""The ml command line: describe, ls, edit (plan), apply, undo.

Every subcommand takes --user and prints a JSON envelope {ok, command, data}.
Set ML_TOKEN to an API key to limit a call to its scopes; every call is logged.
Exit codes: 0 ok, 3 not found, 5 denied, 6 conflict, 8 needs --yes, 10 invalid.
"""

import json
import os
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from PIL import Image

from apikeys import access
from apikeys.models import AccessLog
from app import wrapped, wrapped_views
from ledger import cli_web, mcp, plans
from ledger.models import Plan
from listens import cli_share
from studio import export as studio_export
from studio import layouts as studio_layouts

CONTRACT = {
    "commands": {
        "describe": "Print this contract.",
        "ls": "ml ls --user U --select 'kind=game status=Planning'",
        "work": "ml work --user U --id N: inspect one catalog work (via work_get)",
        "edit": "ml edit --user U --select '...' --set status=Backlog: makes a plan",
        "apply": "ml apply --user U PLAN_ID [--yes]: one transaction",
        "undo": "ml undo --user U PLAN_ID: restores the old values",
        "audit": "ml audit --user U: the last 50 ml and MCP calls",
        "routes": "ml routes [WORD]: every page and action with its path",
        "web": (
            "ml web --user U ROUTE [ARG]... [--data k=v]... [--file k=PATH]... "
            "[--post] [--out FILE]: do anything a page or button does"
        ),
        "card": "ml card --user U --track T [--line N]... [--commentary]: PNG",
        "story": (
            "ml story --user U --track T [--from 1:02] [--seconds 15..60] "
            "[--sound none|song] [--commentary] [--detail artists|composer|file]: MP4"
        ),
        "wrapped": (
            "ml wrapped --user U [--data period=7d] [--data sections=a,b] "
            "[--data layout=collage] [--data K=V]... --out FILE: the Wrapped page; "
            "fmt=png|json|csv|zip|mp4, hero=PATH, playlist=1, pictures=1, "
            "picture=KEY with file=PATH|hide=1|reset=1|lead=1"
        ),
        "studio": (
            "ml studio --user U [--data layout=comment|music|list|milestone] "
            "[--data title=...] [--data notes=...] [--data value=...] "
            "[--data items=a,b] [--data K=V]... [--out FILE]: "
            "list Studio layouts or render a card PNG"
        ),
    },
    "selector": ["kind=", "status=", "title~", "rating>=", "rating<=", "rating="],
    "settable": list(plans.FIELDS),
    "ui_only": [
        "saved_views",
        "bulk_list_cell",
        "secret_key_entry",
    ],
    "batch_limit": plans.LIMIT,
    "exit_codes": {
        "0": "ok",
        "3": "not found",
        "5": "denied",
        "6": "conflict",
        "8": "needs --yes",
        "10": "invalid",
    },
}


class Command(BaseCommand):
    """Plan and apply bulk edits with a JSON envelope."""

    help = "Bulk edits with a preview: describe, ls, edit, apply, undo."

    def add_arguments(self, parser):
        """Add the subcommand and its options."""
        parser.add_argument("action", choices=list(CONTRACT["commands"]))
        parser.add_argument("plan_id", nargs="?", help="plan id, route or word")
        # not "args": Django takes that option name for itself
        parser.add_argument("params", nargs="*", help="route arguments for web")
        parser.add_argument("--data", action="append", default=[], help="k=v")
        parser.add_argument("--file", action="append", default=[], help="k=PATH")
        parser.add_argument("--post", action="store_true")
        parser.add_argument("--limit", type=int, default=20000)
        parser.add_argument("--user")
        parser.add_argument("--select", default="")
        parser.add_argument("--id", type=int, dest="work_id")
        parser.add_argument("--set", action="append", default=[])
        parser.add_argument("--yes", action="store_true")
        parser.add_argument("--track", help="song id or title")
        parser.add_argument("--from", dest="start", default="0", help="1:02 or 62")
        parser.add_argument("--seconds", type=int, default=30)
        parser.add_argument("--sound", choices=["none", "song"], default="none")
        parser.add_argument("--commentary", action="store_true")
        parser.add_argument("--detail", action="append", default=[])
        parser.add_argument(
            "--line", action="append", default=[], help="plain line number"
        )
        parser.add_argument("--font", default="")
        parser.add_argument("--out")

    def _out(self, action, data, *, ok=True):
        self.stdout.write(json.dumps({"ok": ok, "command": action, "data": data}))

    def handle(self, *_args, **o):
        """Run one subcommand."""
        action = o["action"]
        if action == "describe":
            return self._out(action, CONTRACT)
        if action == "routes":
            return self._out(action, cli_web.routes(o["plan_id"] or ""))
        user = get_user_model().objects.filter(username=o["user"]).first()
        if user is None:
            return self._fail(action, "User not found", 3)
        key = None
        try:
            key = access.resolve(user, os.environ.get(access.TOKEN_ENV))
            self._gate(key, action, o)
            self._run(action, user, o)
        except access.AccessError as e:
            access.record(user, key, "ml", action, ok=False, detail=str(e))
            self._fail(action, str(e), 5)
        except plans.PlanError as e:
            access.record(user, key, "ml", action, ok=False, detail=str(e))
            self._fail(action, str(e), e.code)
        else:
            # route and arguments only: values may be secrets
            detail = o["plan_id"] or o["select"] or o["track"] or ""
            if action == "web":
                detail = " ".join([detail, *o["params"]])
            access.record(user, key, "ml", action, ok=True, detail=detail)
        return None

    def _gate(self, key, action, o):
        """Refuse what the API key behind this call may not do."""
        # a page can reach settings and keys, more than a scoped key may
        if action == "web" and key is not None:
            msg = f"ml web takes no API key; unset {access.TOKEN_ENV}"
            raise access.AccessError(msg)
        # these two change something: a Navidrome playlist, a saved picture
        changes = action == "wrapped" and any(
            d == "playlist=1" or d.startswith("picture=") for d in o["data"]
        )
        writes = (
            action in ("edit", "apply", "undo")
            or changes
            or (action == "web" and (o["post"] or o["data"] or o["file"]))
        )
        access.check(key, access.WRITE if writes else access.READ)

    def _fail(self, action, message, code):
        self._out(action, {"error": message}, ok=False)
        raise CommandError(message, returncode=code)

    def _wrapped(self, user, o):
        params = dict(pair.split("=", 1) for pair in o["data"] if "=" in pair)
        tz = timezone.get_current_timezone()
        try:
            if params.get("playlist") == "1":
                count = wrapped_views.playlist(user, params, tz)
                return self._out("wrapped", {"songs": count})
            if params.get("picture") or params.get("pictures") == "1":
                return self._pictures(user, params, tz)
            if not o["out"]:
                self._fail("wrapped", "--out FILE is needed", 10)
            suffix = Path(o["out"]).suffix.lstrip(".")
            if suffix in wrapped_views.FORMATS:
                params.setdefault("fmt", suffix)
            hero = None
            if params.get("hero"):
                hero = Image.open(params["hero"]).convert("RGB")
            data, _, _ = wrapped_views.export(
                user, params, tz, hero=hero, budget=10_000
            )
        except (wrapped.BadWrappedError, OSError) as error:
            self._fail("wrapped", str(error), 10)
        Path(o["out"]).write_bytes(data)
        return self._out("wrapped", {"file": o["out"], "bytes": len(data)})

    def _pictures(self, user, params, tz):
        """List the pictures of a Wrapped, or change the one named by picture=."""
        name = params.get("picture")
        rows = wrapped_views.pictures(user, params, tz, budget=10_000)
        if name:
            action = next((a for a in ("hide", "reset", "lead") if a in params), "")
            data = None
            if params.get("file"):
                action, data = "upload", Path(params["file"]).read_bytes()
            source = next((r["picture"] for r in rows if r["key"] == name), None)
            wrapped_views.change(user, name, action, data, source)
            return self._out("wrapped", {"picture": name, "done": action})
        listed = [
            {
                "key": r["key"],
                "name": r["name"],
                "shown": r["picture"] is not None,
                "changed": r["own"],
            }
            for r in rows
        ]
        return self._out("wrapped", {"pictures": listed})

    def _plan(self, user, plan_id):
        plan = Plan.objects.filter(user=user, pk=plan_id or 0).first()
        if plan is None:
            msg = "Plan not found"
            raise plans.PlanError(msg, 3)
        return plan

    def _work(self, user, o):
        if not o["work_id"]:
            self._fail("work", "--id N is needed", 10)
        result = mcp.call_tool(user, "work_get", {"id": o["work_id"]})
        self._out("work", result)

    def _studio(self, user, o):
        params = dict(pair.split("=", 1) for pair in o["data"] if "=" in pair)
        if not o["out"]:
            return self._out("studio", {"layouts": sorted(studio_layouts.LAYOUTS)})
        layout = params.pop("layout", "comment")
        renderer = studio_layouts.LAYOUTS.get(layout)
        if renderer is None:
            self._fail("studio", f"Unknown layout: {layout}", 10)
        title = params.pop("title", "")
        notes = params.pop("notes", "")
        meta = tuple(x.strip() for x in params.pop("meta", "").split(",") if x.strip())
        if layout == "list":
            items = [x.strip() for x in params.pop("items", "").split(",") if x.strip()]
            image = renderer(title, items, user=user, params=params, subtitle=notes)
        elif layout == "milestone":
            value = params.pop("value", "")
            image = renderer(
                title, value, user=user, params=params, subtitle=notes, meta=meta
            )
        elif layout == "music":
            image = renderer(title, notes=notes, user=user, params=params, meta=meta)
        else:
            media = studio_layouts._as_media(title, notes=notes, meta=meta)
            image = renderer(media, user, params=params)
        raw = studio_export.png_bytes(image)
        Path(o["out"]).write_bytes(raw)
        return self._out(
            "studio", {"layout": layout, "out": o["out"], "bytes": len(raw)}
        )

    def _run(self, action, user, o):
        if action == "web":
            self._out(action, cli_web.run(user, {**o, "target": o["plan_id"]}))
        elif action == "wrapped":
            self._wrapped(user, o)
        elif action == "studio":
            self._studio(user, o)
        elif action in ("card", "story"):
            self._out(action, cli_share.run(user, action, o))
        elif action == "audit":
            self._out(
                action,
                [
                    [
                        r.created_at.isoformat(),
                        r.surface,
                        r.action,
                        r.key.key_id if r.key else None,
                        r.ok,
                        r.detail,
                    ]
                    for r in AccessLog.objects.filter(user=user).select_related("key")[
                        :50
                    ]
                ],
            )
        elif action == "work":
            self._work(user, o)
        elif action == "ls":
            rows = plans.select(user, o["select"])
            self._out(
                action,
                [
                    {
                        "id": r.work_id,
                        "title": r.work.title,
                        "kind": r.work.kind,
                        "status": r.status,
                    }
                    for r in rows
                ],
            )
        elif action == "edit":
            plan = plans.make_plan(user, o["select"], plans.parse_assignments(o["set"]))
            self._out(action, {"plan_id": plan.id, "changes": plan.changes})
        elif action == "apply":
            plan = plans.apply_plan(self._plan(user, o["plan_id"]), confirmed=o["yes"])
            self._out(action, {"plan_id": plan.id, "applied": len(plan.changes)})
        else:
            plan = plans.undo_plan(self._plan(user, o["plan_id"]))
            self._out(action, {"plan_id": plan.id, "restored": len(plan.changes)})
