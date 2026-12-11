from django.contrib import admin

from .models import HourlyAisleVisit, HourlyEntry


class EdgeDataAdmin(admin.ModelAdmin):
    """Rows come only from the edge: staff may look at them, not add or edit."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(HourlyEntry)
class HourlyEntryAdmin(EdgeDataAdmin):
    list_display = ["store", "date", "hour", "entry_count", "updated_at"]
    list_filter = ["store", "date"]
    date_hierarchy = "date"


@admin.register(HourlyAisleVisit)
class HourlyAisleVisitAdmin(EdgeDataAdmin):
    list_display = ["aisle", "date", "hour", "visit_count", "total_dwell_seconds", "updated_at"]
    list_filter = ["aisle__store", "date"]
    date_hierarchy = "date"
