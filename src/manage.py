#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""

import os
import sys
from pathlib import Path

import django
from django.core.management import execute_from_command_line

KEYED_COMMANDS = {
    "backfill_ledger",
    "backfill_music",
    "fetch_covers",
    "import_listens",
    "run_job",
    "shell",
}


def run_as_web_user():
    """Give up root in the container, so a command cannot lock the server out.

    `docker exec` starts as root; files it made (caches, database side files)
    could then not be read or written by the web server.
    """
    if os.getuid() != 0:
        return
    puid, pgid = int(os.getenv("PUID", "1000")), int(os.getenv("PGID", "1000"))
    try:
        installed = Path("db").stat().st_uid == puid
    except OSError:
        return
    if installed:  # on a first start the folder is not the web user's yet
        os.setgroups([])
        os.setgid(pgid)
        os.setuid(puid)


def main():
    """Run administrative tasks."""
    run_as_web_user()
    if "test" in sys.argv:
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.test_settings")
    else:
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

    if len(sys.argv) > 1 and sys.argv[1] in KEYED_COMMANDS:
        # commands that call providers need the vault and panel keys too
        django.setup()
        from integrations import provider_keys  # noqa: PLC0415

        provider_keys.apply()

    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
