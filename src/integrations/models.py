"""Models for integrations."""

from django.db import models


class ProviderKey(models.Model):
    """A provider key saved from the admin panel, Fernet-encrypted."""

    name = models.CharField(max_length=64, primary_key=True)
    value = models.TextField()
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        """Return the setting name only."""
        return self.name
