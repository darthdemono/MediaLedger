"""White-box tests for the unified plan confirmation policy."""

from types import SimpleNamespace

import pytest
from django.test import SimpleTestCase

from ledger import plans

pytestmark = pytest.mark.white_box


class ConfirmationPolicyTests(SimpleTestCase):
    """Verify CLI and MCP share the same confirmation helper."""

    def _plan(self, count):
        return SimpleNamespace(changes=[{} for _ in range(count)])

    def test_cli_only_confirms_above_threshold(self):
        """CLI skips confirmation at CONFIRM_ABOVE and requires it above."""
        at_limit = self._plan(plans.CONFIRM_ABOVE)
        over_limit = self._plan(plans.CONFIRM_ABOVE + 1)

        self.assertFalse(plans.needs_confirmation(at_limit, surface="cli"))
        plans.require_confirmation(at_limit, confirmed=False, surface="cli")

        self.assertTrue(plans.needs_confirmation(over_limit, surface="cli"))
        with self.assertRaises(plans.PlanError) as err:
            plans.require_confirmation(over_limit, confirmed=False, surface="cli")
        self.assertEqual(err.exception.code, 8)
        self.assertIn("--yes", str(err.exception))

        plans.require_confirmation(over_limit, confirmed=True, surface="cli")

    def test_mcp_always_requires_approval(self):
        """MCP always refuses without explicit approval, even for one change."""
        small = self._plan(1)

        self.assertTrue(plans.needs_confirmation(small, surface="mcp"))
        with self.assertRaises(plans.PlanError) as err:
            plans.require_confirmation(small, confirmed=False, surface="mcp")
        self.assertEqual(err.exception.code, 8)
        self.assertIn("approve=true", str(err.exception))

        plans.require_confirmation(small, confirmed=True, surface="mcp")
