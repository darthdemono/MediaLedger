"""White-box tests for the ml studio CLI subcommand."""

import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.test import SimpleTestCase
from PIL import Image

pytestmark = pytest.mark.white_box


class MlStudioCommandTests(SimpleTestCase):
    """Verify ml studio lists layouts and renders PNG output through studio.layouts."""

    def _call(self, *args):
        out = StringIO()
        call_command("ml", *args, stdout=out)
        return json.loads(out.getvalue())

    def test_describe_lists_studio(self):
        """Contract advertises the studio command."""
        data = self._call("describe")
        self.assertTrue(data["ok"])
        self.assertIn("studio", data["data"]["commands"])

    def test_studio_lists_layouts_without_out(self):
        """Calling ml studio without --out returns the sorted layout registry."""
        fake_user = object()
        with (
            patch(
                "ledger.management.commands.ml.get_user_model"
            ) as mock_get_user_model,
            patch("ledger.management.commands.ml.access.record"),
        ):
            qs = mock_get_user_model.return_value.objects.filter.return_value
            qs.first.return_value = fake_user
            data = self._call("studio", "--user", "tester")
        self.assertTrue(data["ok"])
        self.assertEqual(
            data["data"]["layouts"], ["comment", "list", "milestone", "music"]
        )

    def test_studio_renders_milestone_png(self):
        """Calling ml studio with --out writes a valid PNG image."""
        fake_user = object()
        fake_img = Image.new("RGB", (64, 64), (10, 20, 30))
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch(
                "ledger.management.commands.ml.get_user_model"
            ) as mock_get_user_model,
            patch("ledger.management.commands.ml.access.record"),
            patch(
                "ledger.management.commands.ml.studio_layouts.LAYOUTS",
                {"milestone": lambda *_a, **_kw: fake_img},
            ),
        ):
            qs = mock_get_user_model.return_value.objects.filter.return_value
            qs.first.return_value = fake_user
            target = Path(tmp) / "milestone.png"
            data = self._call(
                "studio",
                "--user",
                "tester",
                "--data",
                "layout=milestone",
                "--data",
                "title=2026",
                "--data",
                "value=42 films",
                "--out",
                str(target),
            )
            self.assertTrue(data["ok"])
            self.assertEqual(data["data"]["layout"], "milestone")
            self.assertTrue(target.exists())
            self.assertGreater(data["data"]["bytes"], 0)
            self.assertEqual(target.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")
