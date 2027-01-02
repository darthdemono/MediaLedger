"""Automated UI/UX consistency contract guarding against session-to-session drift."""

import re

import pytest
from django.conf import settings
from django.test import SimpleTestCase

pytestmark = pytest.mark.black_box


_FIXED_MODAL = re.compile(r"\b(?:w-152|w-96)\b")
_OLD_VH = "max-h-[90vh]"
_CARD_INCLUDE = "app/components/media_card.html"
_GRID_LINE = re.compile(r'class="[^"]*\bmedia-grid\b[^"]*"')


class UIConsistencyTests(SimpleTestCase):
    """Fail when a template reintroduces known layout or modal regressions."""

    def _templates(self):
        return sorted((settings.BASE_DIR / "templates").rglob("*.html"))

    def test_no_fixed_width_modals_or_old_vh(self):
        """Modals must use responsive max-w-* and 90dvh instead of fixed widths/90vh."""
        bad = []
        for path in self._templates():
            text = path.read_text(errors="ignore")
            rel = path.relative_to(settings.BASE_DIR)
            for idx, line in enumerate(text.splitlines(), 1):
                if _OLD_VH in line:
                    bad.append(f"{rel}:{idx}: {_OLD_VH} (use max-h-[90dvh])")
                if _FIXED_MODAL.search(line) and (
                    "max-h-" in line or "fixed" in line or "rounded-xl" in line
                ):
                    bad.append(f"{rel}:{idx}: fixed modal width (use w-full max-w-*)")
        self.assertEqual(bad, [])

    def test_media_card_grids_use_journal_grid(self):
        """Any media-grid rendering media_card.html must include ml-journal-grid."""
        bad = []
        for path in self._templates():
            text = path.read_text(errors="ignore")
            if _CARD_INCLUDE not in text or "media-grid" not in text:
                continue
            rel = path.relative_to(settings.BASE_DIR)
            for idx, line in enumerate(text.splitlines(), 1):
                match = _GRID_LINE.search(line)
                if match and "ml-journal-grid" not in match.group(0):
                    bad.append(f"{rel}:{idx}: media-grid missing ml-journal-grid")
        self.assertEqual(bad, [])

    def test_fixed_inset_modals_have_padding_and_scroll(self):
        """Every fixed inset-0 modal overlay (except mobile sidebar) needs p-4."""
        bad = []
        for path in self._templates():
            text = path.read_text(errors="ignore")
            rel = path.relative_to(settings.BASE_DIR)
            for idx, line in enumerate(text.splitlines(), 1):
                if "fixed inset-0" not in line or "lg:hidden" in line:
                    continue
                if "p-4" not in line:
                    bad.append(f"{rel}:{idx}: fixed inset-0 missing p-4")
        self.assertEqual(bad, [])

    def test_canonical_heading_classes(self):
        """Exact legacy page/section heading combos must use .ml-* primitives."""
        raw_h1 = 'class="text-3xl font-bold mb-2"'
        raw_h2 = 'class="text-xl font-semibold mb-4"'
        bad = []
        for path in self._templates():
            text = path.read_text(errors="ignore")
            rel = path.relative_to(settings.BASE_DIR)
            for idx, line in enumerate(text.splitlines(), 1):
                if "<h1" in line and raw_h1 in line:
                    bad.append(f"{rel}:{idx}: use .ml-page-title")
                if "<h2" in line and raw_h2 in line:
                    bad.append(f"{rel}:{idx}: use .ml-section-title")
        self.assertEqual(bad, [])
