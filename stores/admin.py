from django.contrib import admin, messages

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

    @admin.action(description="Generate a new edge token (replaces the old one)")
    def generate_edge_token(self, request, queryset):
        for store in queryset:
            token = store.generate_edge_token()
            # Shown once; only the hash is stored.
            self.message_user(
                request,
                f"New edge token for {store.code}: {token} — copy it now, "
                "it will not be shown again.",
                level=messages.WARNING,
            )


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
