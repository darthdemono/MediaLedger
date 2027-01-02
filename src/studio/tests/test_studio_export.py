"""White-box tests for Media Studio export helpers."""

import io
import json
import zipfile

import pytest
from django.test import SimpleTestCase
from PIL import Image

from studio import export

pytestmark = pytest.mark.white_box


class StudioExportTests(SimpleTestCase):
    """Verify PNG, ZIP, and JSON export helpers."""

    def test_png_and_zip_and_json_roundtrip(self):
        """Exports produce valid PNG, ZIP archive, and UTF-8 JSON bytes."""
        img = Image.new("RGB", (64, 64), (10, 20, 30))
        png = export.png_bytes(img)
        self.assertEqual(Image.open(io.BytesIO(png)).size, (64, 64))

        raw_json = export.json_bytes({"title": "Arrival", "score": 4.5})
        self.assertEqual(json.loads(raw_json)["title"], "Arrival")

        bundle = export.zip_bundle([("card.png", png), ("data.json", raw_json)])
        with zipfile.ZipFile(io.BytesIO(bundle)) as zf:
            self.assertEqual(zf.namelist(), ["card.png", "data.json"])
            self.assertEqual(zf.read("card.png"), png)
