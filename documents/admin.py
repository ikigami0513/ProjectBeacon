"""Unfold admin of the document vault (access restricted by ``BeaconAdminSite``, D-013).

Media files are never public (D-012): no page of this admin links to ``file.url`` nor previews
a file inline (an SVG may embed scripts).
"""

from django.contrib import admin
from django.http import HttpResponse
from django.template.defaultfilters import filesizeformat
from unfold.admin import ModelAdmin
from unfold.widgets import UnfoldAdminFileFieldWidget

from documents.models import Document, DocumentTag
from documents.services.exports import build_documents_zip


class UploadOnlyFileWidget(UnfoldAdminFileFieldWidget):
    """Unfold upload input that never renders the stored file, hence never its URL.

    The current file is shown by ``DocumentAdmin.current_file`` instead, without a link. As the
    field is required, there is no "clear" checkbox to lose either.
    """

    def is_initial(self, value) -> bool:
        return False


@admin.register(DocumentTag)
class DocumentTagAdmin(ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name", "slug")


@admin.register(Document)
class DocumentAdmin(ModelAdmin):
    list_display = ("title", "slug", "mime_type", "file_size", "uploaded_at", "uploaded_by")
    list_filter = ("tags",)
    search_fields = ("title", "slug", "notes")
    filter_horizontal = ("tags",)
    readonly_fields = (
        "current_file",
        "file_size_bytes",
        "mime_type",
        "uploaded_at",
        "uploaded_by",
    )
    fieldsets = (
        (None, {"fields": ("title", "slug", "file", "current_file", "tags", "notes")}),
        (
            "Métadonnées",
            {"fields": ("file_size_bytes", "mime_type", "uploaded_by", "uploaded_at")},
        ),
    )
    actions = ("download_zip_archive",)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "file":
            kwargs["widget"] = UploadOnlyFileWidget
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    @admin.display(description="fichier actuel")
    def current_file(self, obj: Document) -> str:
        if not obj.file:
            return self.get_empty_value_display()
        return (
            f"{obj.file.name} — {filesizeformat(obj.file_size_bytes)} — "
            f"{obj.mime_type or 'type inconnu'}"
        )

    @admin.display(description="taille", ordering="file_size_bytes")
    def file_size(self, obj: Document) -> str:
        return filesizeformat(obj.file_size_bytes)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.uploaded_by = request.user
        super().save_model(request, obj, form, change)

    @admin.action(description="Télécharger l'archive ZIP", permissions=("view",))
    def download_zip_archive(self, request, queryset):
        archive = build_documents_zip(queryset)
        response = HttpResponse(archive.getvalue(), content_type="application/zip")
        response["Content-Disposition"] = 'attachment; filename="documents.zip"'
        return response
