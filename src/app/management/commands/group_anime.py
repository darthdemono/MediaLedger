"""Put seasons, films and specials of one franchise under its first show."""

from django.core.management.base import BaseCommand

from app import anime_franchise
from app.models import Item
from users.models import User


class Command(BaseCommand):
    """Dry run by default; --apply writes the links."""

    help = "Group MAL anime entries into franchises (dry run unless --apply)."

    def add_arguments(self, parser):
        """Add the flags."""
        parser.add_argument("--apply", action="store_true")
        parser.add_argument("--user", default="")

    def handle(self, *args, **options):  # noqa: ARG002
        """Print every group; write links with --apply."""
        users = (
            User.objects.filter(username=options["user"])
            if options["user"]
            else User.objects.all()
        )
        for user in users:
            rows = anime_franchise.run(user, dry=not options["apply"])
            titles = dict(
                Item.objects.filter(source="mal", media_type="anime").values_list(
                    "media_id", "title"
                )
            )
            for root, kids in rows.items():
                self.stdout.write(f"{titles.get(root, root)} ({root})")
                for child, kind, number in kids:
                    self.stdout.write(
                        f"    {kind} {number}: {titles.get(child, child)}"
                    )
