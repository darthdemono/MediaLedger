"""Tests for portable settings and exported template variables."""

import pytest
from django.test import RequestFactory, TestCase, override_settings

from app.context_processors import export_vars

pytestmark = pytest.mark.white_box


class PortabilitySettingsTests(TestCase):
    """Verify ML_REPO_URL export and auto-login alias."""

    def test_export_vars_includes_repo_url(self):
        """export_vars exposes ML_REPO_URL from settings."""
        request = RequestFactory().get("/")
        with override_settings(ML_REPO_URL="https://example.org/ml"):
            ctx = export_vars(request)
        self.assertEqual(ctx["ML_REPO_URL"], "https://example.org/ml")
