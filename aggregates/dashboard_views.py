"""Store data endpoints for the dashboard. Each one uses the access rule in
stores.access, so an account only sees the stores linked to it."""

import datetime
import zoneinfo

from django.db.models import Sum
from django.http import JsonResponse
from django.utils import timezone

from stores.access import login_required_json, store_access_required
from stores.models import Store

from .api import allow_methods, private
from .models import HourlyAisleVisit, HourlyEntry


def store_data(store):
    return {"code": store.code, "name": store.name, "time_zone": store.time_zone}


@allow_methods("GET")
@private
@login_required_json
def store_list(request):
    stores = Store.objects.filter(memberships__user=request.user).order_by("code")
    return JsonResponse({"stores": [store_data(store) for store in stores]})


def store_today(store):
    return timezone.now().astimezone(zoneinfo.ZoneInfo(store.time_zone)).date()


@allow_methods("GET")
@private
@store_access_required
def store_overview(request, store):
    """Daily values for one store.

    `?date=YYYY-MM-DD` selects the day; without it, today in the store's time
    zone. `entry_count` is null for an hour the edge did not measure.
    """
    raw_date = request.GET.get("date")
    if raw_date is None:
        day = store_today(store)
    else:
        try:
            day = datetime.date.fromisoformat(raw_date)
        except ValueError:
            day = None
        if day is None or len(raw_date) != 10:
            return JsonResponse(
                {"detail": "Give the date as YYYY-MM-DD, e.g. 2026-12-05."}, status=400
            )

    counts = dict(
        HourlyEntry.objects.filter(store=store, date=day).values_list("hour", "entry_count")
    )
    entries_by_hour = [
        {"hour": hour, "entry_count": counts.get(hour)} for hour in range(24)
    ]

    totals = {
        row["aisle"]: row
        for row in HourlyAisleVisit.objects.filter(aisle__store=store, date=day)
        .values("aisle")
        .annotate(visits=Sum("visit_count"), dwell=Sum("total_dwell_seconds"))
    }
    aisles = []
    for aisle in store.aisles.order_by("code"):
        row = totals.get(aisle.pk)
        visits = row["visits"] if row else 0
        average = round(row["dwell"] / visits, 1) if visits else None
        aisles.append(
            {
                "code": aisle.code,
                "name": aisle.name,
                "visits": visits,
                "average_dwell_seconds": average,
            }
        )

    return JsonResponse(
        {
            "store": store_data(store),
            "date": day.isoformat(),
            "total_entries": sum(counts.values()),
            "entries_by_hour": entries_by_hour,
            "aisles": aisles,
        }
    )
