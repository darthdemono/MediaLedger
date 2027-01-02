"""Contract test harness validating the reference media-service plugin."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.test import SimpleTestCase

from plugins import adapter

pytestmark = pytest.mark.white_box

SAMPLE_DIR = (
    Path(__file__).resolve().parents[3] / "docs" / "examples" / "sample_media_plugin"
)


def _load_sample_module():
    spec = importlib.util.spec_from_file_location(
        "sample_media_plugin", SAMPLE_DIR / "plugin.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SampleMediaPluginContractTests(SimpleTestCase):
    """Ensure the reference template conforms to plugins.adapter."""

    def test_manifest_declares_all_media_server_hooks(self):
        """Manifest capabilities cover every hook in MEDIA_SERVER_HOOKS."""
        data = json.loads((SAMPLE_DIR / "manifest.json").read_text(encoding="utf-8"))
        manifest = SimpleNamespace(**data)
        self.assertEqual(adapter.supported_hooks(manifest), adapter.MEDIA_SERVER_HOOKS)

    def test_all_hook_outputs_validate(self):
        """Every hook function returns output accepted by validate_result."""
        module = _load_sample_module()
        for hook in adapter.MEDIA_SERVER_HOOKS:
            fn = getattr(module, hook)
            out = fn(params={"id": "sample-1", "q": "Test"}, credentials={})
            self.assertEqual(adapter.validate_result(hook, out), out)
