"""Unfold admin of the encyclopedia (access restricted by ``BeaconAdminSite``, D-013).

The admin is author-only, so ``EntityAdmin`` shows every status and the author notes.
"""

from django.contrib import admin
from django.forms.models import BaseInlineFormSet
from unfold.admin import ModelAdmin, TabularInline

from lore.models import (
    DUPLICATE_APPEARANCE_MESSAGE,
    DUPLICATE_RELATION_MESSAGE,
    Entity,
    EntityCategory,
    EntityRelation,
    EntityTag,
    RelationType,
    Work,
    WorkAppearance,
)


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


class OutgoingRelationFormSet(BaseInlineFormSet):
    def get_unique_error_message(self, unique_check):
        # Django's default message shows the technical field names.
        return DUPLICATE_RELATION_MESSAGE


class OutgoingRelationInline(TabularInline):
    """Relations whose source is the edited entity.

    Incoming relations are consulted in ``EntityRelationAdmin`` (search by the entity's name).
    """

    model = EntityRelation
    formset = OutgoingRelationFormSet
    fk_name = "source"
    extra = 0
    fields = ("relation_type", "target", "note")
    autocomplete_fields = ("target",)
    verbose_name = "relation sortante"
    verbose_name_plural = "relations sortantes"

    def get_queryset(self, request):
        # ``EntityRelation.__str__``, shown above each row, reads all three. Author-only admin.
        return super().get_queryset(request).select_related("source", "relation_type", "target")


class WorkAppearanceFormSet(BaseInlineFormSet):
    def get_unique_error_message(self, unique_check):
        # Django's default message shows the technical field names.
        return DUPLICATE_APPEARANCE_MESSAGE


class BaseWorkAppearanceInline(TabularInline):
    model = WorkAppearance
    formset = WorkAppearanceFormSet
    extra = 0

    def get_queryset(self, request):
        # ``WorkAppearance.__str__``, shown above each row, reads both. Author-only admin.
        return super().get_queryset(request).select_related("work", "entity")


class EntityWorkAppearanceInline(BaseWorkAppearanceInline):
    """Works in which the edited entity appears."""

    fields = ("work", "role_label", "work_notes_markdown")
    autocomplete_fields = ("work",)


class WorkEntityAppearanceInline(BaseWorkAppearanceInline):
    """Entities appearing in the edited work."""

    fields = ("entity", "role_label", "work_notes_markdown")
    autocomplete_fields = ("entity",)


@admin.register(Work)
class WorkAdmin(ModelAdmin):
    list_display = ("title", "slug", "medium", "status", "created_at")
    list_filter = ("medium", "status")
    search_fields = ("title", "slug")
    readonly_fields = ("created_at",)
    inlines = (WorkEntityAppearanceInline,)
    fields = ("title", "slug", "medium", "status", "summary", "cover_document", "created_at")


@admin.register(Entity)
class EntityAdmin(ModelAdmin):
    list_display = ("name", "slug", "category", "canon_status", "updated_at", "created_by")
    list_filter = ("category", "canon_status", "tags")
    list_select_related = ("category", "created_by")
    search_fields = ("name", "slug", "summary")
    filter_horizontal = ("tags", "documents")
    readonly_fields = ("created_by", "created_at", "updated_at")
    inlines = (OutgoingRelationInline, EntityWorkAppearanceInline)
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


@admin.register(EntityRelation)
class EntityRelationAdmin(ModelAdmin):
    """Every relation, incoming ones included: search by the name of either entity."""

    list_display = ("source", "relation_type", "target", "note")
    list_filter = ("relation_type",)
    list_select_related = ("source", "relation_type", "target")
    search_fields = ("source__name", "target__name")
    autocomplete_fields = ("source", "target")
