from django.urls import path

from . import dashboard_views, edge_views

urlpatterns = [
    path("edge/aggregates", edge_views.receive_aggregates, name="edge-aggregates"),
    path("stores", dashboard_views.store_list, name="store-list"),
    path(
        "stores/<slug:store_code>/overview",
        dashboard_views.store_overview,
        name="store-overview",
    ),
]
