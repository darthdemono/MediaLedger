"""Everything picked is drawn, over as many 9:16 pages as it takes."""

from django.test import SimpleTestCase

from app import wrapped_render


def section(key, count, *, pictured=True):
    """Make a report section with that many rows."""
    rows = [
        {
            "name": f"{key} {i}",
            "sub": "",
            "value": 3,
            "move": "",
            "art": ("artist", f"{key}{i}") if pictured else None,
        }
        for i in range(count)
    ]
    return {"key": key, "title": key, "rows": rows}


class NoArt:
    """No pictures anywhere."""

    def __call__(self, ref):
        """Return nothing."""

    def lead(self):
        """Return no decision."""
        return False, None


REPORT = {
    "label": "This year",
    "user": "u",
    "sections": [
        section("top_artists", 60),
        section("top_albums", 3),
        section("top_genres", 40, pictured=False),
        section("clock", 24, pictured=False),
        section("movie", 0),
    ],
}


class Pages(SimpleTestCase):
    """Pages."""

    def test_no_row_is_dropped_or_off_the_page(self):
        """Long lists carry on; every box stays inside the frame."""
        look = wrapped_render.style({})
        full = [s for s in REPORT["sections"] if s["rows"]]
        plan = wrapped_render._flow(full, look, wrapped_render.TOP + 484)
        seen = {}
        for places in plan:
            for part, (x, y, width, height) in places:
                seen.setdefault(part["key"], []).extend(r["name"] for r in part["rows"])
                self.assertLessEqual(x + width, wrapped_render.WIDTH)
                self.assertLessEqual(y + height, wrapped_render.HEIGHT)
        self.assertEqual(seen, {s["key"]: [r["name"] for r in s["rows"]] for s in full})

    def test_every_layout_draws_every_list(self):
        """A layout with its own page keeps the other lists on further pages."""
        want = {"poster": 2, "collage": 3, "spotlight": 3, "festival": 2}
        for layout in wrapped_render.LAYOUTS:
            look = wrapped_render.style({"layout": layout})
            made = wrapped_render.pages(REPORT, look, NoArt())
            self.assertGreaterEqual(len(made), want.get(layout, 2), layout)
            for make in made:
                image = wrapped_render._story(make(), look)
                self.assertEqual(image.size, (1080, 1920), layout)

    def test_receipt_keeps_every_row(self):
        """Splitting a receipt loses nothing."""
        full = [s for s in REPORT["sections"] if s["rows"]]
        slips = wrapped_render._slips(full)
        rows = [r["name"] for slip in slips for s in slip for r in s["rows"]]
        self.assertEqual(rows, [r["name"] for s in full for r in s["rows"]])
