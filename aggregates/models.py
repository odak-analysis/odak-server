"""Hourly totals received from the edge.

Each row holds the latest running total for one key of the aggregate data
format (docs/aggregate-format.md). A repeated send replaces the row's values.
"""

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from stores.models import Aisle, Store

HOUR_VALIDATORS = [MinValueValidator(0), MaxValueValidator(23)]


class HourlyEntry(models.Model):
    """Entry crossings in one store-local hour. Key: (store, date, hour)."""

    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="hourly_entries")
    date = models.DateField()
    hour = models.PositiveSmallIntegerField(validators=HOUR_VALIDATORS)
    entry_count = models.PositiveIntegerField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["store__code", "date", "hour"]
        verbose_name_plural = "hourly entries"
        constraints = [
            models.UniqueConstraint(
                fields=["store", "date", "hour"], name="unique_hourly_entry"
            ),
            models.CheckConstraint(
                condition=models.Q(hour__lte=23), name="hourly_entry_hour_range"
            ),
        ]

    def __str__(self):
        return f"{self.store.code} {self.date} {self.hour:02d}:00 — {self.entry_count}"


class HourlyAisleVisit(models.Model):
    """Aisle visits that ended in one store-local hour. Key: (aisle, date, hour)."""

    aisle = models.ForeignKey(Aisle, on_delete=models.CASCADE, related_name="hourly_visits")
    date = models.DateField()
    hour = models.PositiveSmallIntegerField(validators=HOUR_VALIDATORS)
    visit_count = models.PositiveIntegerField()
    total_dwell_seconds = models.FloatField(validators=[MinValueValidator(0)])
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["aisle__store__code", "aisle__code", "date", "hour"]
        constraints = [
            models.UniqueConstraint(
                fields=["aisle", "date", "hour"], name="unique_hourly_aisle_visit"
            ),
            models.CheckConstraint(
                condition=models.Q(hour__lte=23), name="hourly_aisle_visit_hour_range"
            ),
            models.CheckConstraint(
                condition=models.Q(total_dwell_seconds__gte=0),
                name="hourly_aisle_visit_dwell_not_negative",
            ),
        ]

    def __str__(self):
        return (
            f"{self.aisle.store.code}/{self.aisle.code} {self.date} {self.hour:02d}:00 — "
            f"{self.visit_count} visits"
        )
