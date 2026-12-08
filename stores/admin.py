from django.contrib import admin
from django.template.response import TemplateResponse
from django.utils.cache import add_never_cache_headers

from .models import Aisle, Store, StoreMembership


class AisleInline(admin.TabularInline):
    model = Aisle
    extra = 0


class StoreMembershipInline(admin.TabularInline):
    model = StoreMembership
    extra = 0
    autocomplete_fields = ["user"]


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "time_zone", "has_edge_token", "edge_token_created_at"]
    search_fields = ["code", "name"]
    readonly_fields = ["has_edge_token", "edge_token_created_at"]
    inlines = [AisleInline, StoreMembershipInline]
    actions = ["generate_edge_token"]

    @admin.display(boolean=True, description="Edge token")
    def has_edge_token(self, obj):
        return obj.has_edge_token

    @admin.action(
        description="Generate a new edge token (replaces the old one)",
        permissions=["change"],
    )
    def generate_edge_token(self, request, queryset):
        # The tokens go straight into this response and nowhere else: not into
        # the message framework, which can keep them in the session table.
        tokens = [(store, store.generate_edge_token()) for store in queryset]
        response = TemplateResponse(
            request,
            "admin/stores/store/edge_tokens.html",
            {
                **self.admin_site.each_context(request),
                "title": "New edge tokens",
                "opts": self.model._meta,
                "tokens": tokens,
            },
        )
        add_never_cache_headers(response)
        return response


@admin.register(Aisle)
class AisleAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "store"]
    list_filter = ["store"]
    search_fields = ["code", "name", "store__code"]


@admin.register(StoreMembership)
class StoreMembershipAdmin(admin.ModelAdmin):
    list_display = ["user", "store"]
    list_filter = ["store"]
    search_fields = ["user__username", "store__code"]
    autocomplete_fields = ["user", "store"]
