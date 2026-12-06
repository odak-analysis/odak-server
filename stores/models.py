import hashlib
import hmac
import secrets
import zoneinfo

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


def validate_time_zone(value):
    if value not in zoneinfo.available_timezones():
        raise ValidationError(f"{value} is not a known IANA time zone, e.g. Europe/Istanbul.")


def hash_edge_token(token):
    """Return the SHA-256 hex digest that is stored instead of the token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class Store(models.Model):
    code = models.SlugField(
        max_length=32,
        unique=True,
        help_text="Short code used in the edge configuration and payloads, e.g. store-01.",
    )
    name = models.CharField(max_length=100)
    time_zone = models.CharField(
        max_length=64,
        default="Europe/Istanbul",
        validators=[validate_time_zone],
        help_text="IANA time zone of the store, e.g. Europe/Istanbul.",
    )
    edge_token_hash = models.CharField(max_length=64, blank=True, editable=False)
    edge_token_created_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} ({self.name})"

    def generate_edge_token(self):
        """Create a new edge token, store only its hash and return the token.

        The token is returned once so the admin can show it; it cannot be read
        back later. A new token replaces the previous one.
        """
        token = secrets.token_urlsafe(32)
        self.edge_token_hash = hash_edge_token(token)
        self.edge_token_created_at = timezone.now()
        self.save(update_fields=["edge_token_hash", "edge_token_created_at"])
        return token

    def check_edge_token(self, token):
        if not self.edge_token_hash or not token:
            return False
        return hmac.compare_digest(self.edge_token_hash, hash_edge_token(token))

    @property
    def has_edge_token(self):
        return bool(self.edge_token_hash)


class Aisle(models.Model):
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="aisles")
    code = models.SlugField(
        max_length=32,
        help_text="Short code used in the edge configuration and payloads, e.g. aisle-02.",
    )
    name = models.CharField(max_length=100)

    class Meta:
        ordering = ["store__code", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["store", "code"], name="unique_aisle_code_per_store"
            )
        ]

    def __str__(self):
        return f"{self.store.code}/{self.code} ({self.name})"


class StoreMembership(models.Model):
    """Links an account to a store it may see."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="store_memberships",
    )
    store = models.ForeignKey(
        Store, on_delete=models.CASCADE, related_name="memberships"
    )

    class Meta:
        ordering = ["user__username", "store__code"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "store"], name="unique_store_membership"
            )
        ]

    def __str__(self):
        return f"{self.user} → {self.store.code}"
