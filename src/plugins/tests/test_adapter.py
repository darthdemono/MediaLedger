"""White-box tests for the Media Service Plugin Contract."""

from types import SimpleNamespace
from unittest import mock

import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase

from plugins import adapter, host

pytestmark = pytest.mark.white_box


class MediaServiceAdapterTests(TestCase):
    """Hook capability checks, validation, and sandbox dispatch."""

    def setUp(self):
        """Create a test user and fake plugin manifest."""
        self.user = get_user_model().objects.create_user(username="plug", password="p")  # noqa: S106
        self.manifest = SimpleNamespace(
            id="my-server",
            capabilities=["list_library", "now_playing", "pull_progress"],
            raw={},
        )

    def test_supported_hooks_filters_to_contract(self):
        """Only recognized media-service hook names are returned."""
        manifest = SimpleNamespace(
            capabilities=["list_library", "bogus_hook", "now_playing"],
            raw={},
        )
        self.assertEqual(
            adapter.supported_hooks(manifest), ("list_library", "now_playing")
        )

    def test_validate_result_enforces_required_keys(self):
        """Rows missing required keys raise PluginError."""
        ok = [{"id": "1", "title": "Arrival"}]
        self.assertEqual(adapter.validate_result("list_library", ok), ok)
        with pytest.raises(host.PluginError):
            adapter.validate_result("list_library", [{"id": "1"}])
        with pytest.raises(host.PluginError):
            adapter.validate_result("now_playing", {"title": "not-a-list"})

    def test_call_hook_refuses_undeclared_capability(self):
        """Calling a hook the plugin did not declare fails before execution."""
        with pytest.raises(host.PluginError):
            adapter.call_hook(self.user, self.manifest, "push_progress")

    def test_call_hook_dispatches_through_sandbox(self):
        """Declared hooks run through plugins.host.run and validate output."""
        sample = [{"id": "42", "progress": 7}]
        with mock.patch("plugins.adapter.host.run", return_value=sample) as run_mock:
            got = adapter.call_hook(
                self.user, self.manifest, "pull_progress", params={"since": 0}
            )
        self.assertEqual(got, sample)
        run_mock.assert_called_once_with(
            self.user,
            self.manifest,
            "pull_progress",
            params={"since": 0},
            credentials=None,
        )
