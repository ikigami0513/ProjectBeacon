"""Unfold admin of the encyclopedia reference tables (access restricted by ``BeaconAdminSite``,
D-013)."""

from django.contrib import admin
from unfold.admin import ModelAdmin

from lore.models import EntityCategory, EntityTag, RelationType


@admin.register(EntityCategory)
class EntityCategoryAdmin(ModelAdmin):
    list_display = ("name", "slug", "icon", "color", "sort_order")
    list_editable = ("sort_order",)
    search_fields = ("name", "slug")


@admin.register(EntityTag)
class EntityTagAdmin(ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "slug")


@admin.register(RelationType)
class RelationTypeAdmin(ModelAdmin):
    list_display = ("name", "inverse_name", "is_hierarchical")
    list_filter = ("is_hierarchical",)
    search_fields = ("name", "inverse_name")
