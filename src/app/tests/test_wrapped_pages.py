"""Everything picked is drawn, over as many 9:16 pages as it takes."""

import pytest
from django.test import SimpleTestCase

from app import wrapped_render

pytestmark = pytest.mark.white_box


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

    def test_customization_options_render(self):
        """Custom colours, opacity, border, radius, labels, and pictures=0 render."""
        params = {
            "layout": "poster",
            "pictures": "0",
            "bg_top": "#101820",
            "bg_bottom": "203040",
            "panel": "112233",
            "text": "ffffff",
            "muted": "99aabb",
            "accent": "bac964",
            "radius": "32",
            "tile_radius": "16",
            "panel_opacity": "65",
            "border": "2",
            "pad": "64",
            "scale": "110",
            "subtitle": "Custom subtitle",
            "footer": "Custom footer",
            "show_period": "0",
            "show_ranks": "0",
            "show_moves": "0",
        }
        look = wrapped_render.style(params)
        self.assertFalse(look["pictures"])
        self.assertFalse(look["thumbs"])
        self.assertEqual(look["colors"][0], "#101820")
        self.assertEqual(look["colors"][5], "#bac964")
        for layout in ("poster", "collage", "spotlight"):
            cur = {**look, "layout": layout, "tile_labels": "below"}
            made = wrapped_render.pages(REPORT, cur, NoArt())
            self.assertGreaterEqual(len(made), 1, layout)
            self.assertEqual(wrapped_render._story(made[0](), cur).size, (1080, 1920))

    def test_bad_colour_rejected(self):
        """Invalid hex colours raise BadWrappedError."""
        with self.assertRaises(wrapped_render.BadWrappedError):
            wrapped_render.style({"panel": "not-a-hex"})

    def test_clock_defaults_full_width_and_spans_override(self):
        """Listening clock defaults to full width; spans overrides any section."""
        look = wrapped_render.style({"spans": "top_genres:full,clock:half"})
        self.assertEqual(wrapped_render._span_of(section("clock", 24), look), "half")
        self.assertEqual(
            wrapped_render._span_of(section("top_genres", 5, pictured=False), look),
            "full",
        )
        default_look = wrapped_render.style({})
        self.assertEqual(
            wrapped_render._span_of(section("clock", 24), default_look), "full"
        )
        self.assertEqual(
            wrapped_render._span_of(
                section("top_genres", 5, pictured=False), default_look
            ),
            "half",
        )

    def test_insta_padding_defaults_and_per_side_overrides(self):
        """Defaults optimize for Insta Stories; pad and per-side params override."""
        d = wrapped_render.style({})
        self.assertEqual(wrapped_render._pads(d), (250, 250, 64, 64))
        all_p = wrapped_render.style({"pad": "40"})
        self.assertEqual(wrapped_render._pads(all_p), (40, 40, 40, 40))
        mixed = wrapped_render.style({"pad": "40", "pad_top": "250", "pad_right": "80"})
        self.assertEqual(wrapped_render._pads(mixed), (250, 40, 40, 80))

    def test_per_section_limits_parse(self):
        """limits=key:count parses per-list item counts."""
        look = wrapped_render.style({"limits": "top_artists:10,top_genres:8"})
        self.assertEqual(look["limits"], {"top_artists": 10, "top_genres": 8})

    def test_left_right_column_pinning(self):
        """Sections pinned to left or right stay in their chosen column."""
        look = wrapped_render.style(
            {"spans": "top_artists:right,top_genres:left", "pad": "48"}
        )
        secs = [
            section("top_artists", 5),
            section("top_genres", 5, pictured=False),
        ]
        plan = wrapped_render._flow(secs, look, 220)
        xs = {part["key"]: box[0] for part, box in plan[0]}
        self.assertGreater(xs["top_artists"], xs["top_genres"])
