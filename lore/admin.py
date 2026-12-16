"""Unfold admin of the encyclopedia (access restricted by ``BeaconAdminSite``, D-013).

The admin is author-only, so ``EntityAdmin`` shows every status and the author notes.
"""

from django.contrib import admin
from unfold.admin import ModelAdmin

from lore.models import Entity, EntityCategory, EntityTag, RelationType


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


@admin.register(Entity)
class EntityAdmin(ModelAdmin):
    list_display = ("name", "slug", "category", "canon_status", "updated_at", "created_by")
    list_filter = ("category", "canon_status", "tags")
    list_select_related = ("category", "created_by")
    search_fields = ("name", "slug", "summary")
    filter_horizontal = ("tags", "documents")
    readonly_fields = ("created_by", "created_at", "updated_at")
    fieldsets = (
        (None, {"fields": ("name", "slug", "aliases", "category", "tags", "canon_status")}),
        ("Contenu", {"fields": ("summary", "body_markdown", "custom_attributes")}),
        ("Médias", {"fields": ("cover_document", "documents")}),
        ("Coulisses", {"fields": ("author_notes",)}),
        ("Métadonnées", {"fields": ("created_by", "created_at", "updated_at")}),
    )

    def save_model(self, request, obj, form, change):
        # On change, ``created_by`` is read-only, so the original author is kept.
        if not change:
            obj.created_by = request.user
        super().save_model(request, obj, form, change)
