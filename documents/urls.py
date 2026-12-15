from django.urls import path

from documents.views import files, selection, vault, vault_write

app_name = "documents"

urlpatterns = [
    path("", vault.vault_list, name="list"),
    # Fixed routes use two segments, so they never shadow a document slug such as "new".
    path("new/upload/", vault_write.vault_upload, name="upload"),
    path("selection/zip/", selection.selection_zip, name="selection_zip"),
    # The only media routes of the project (D-014): no @login_not_required, ever.
    path("<slug:slug>/file/", files.document_file, name="file"),
    path("<slug:slug>/thumbnail/", files.document_thumbnail, name="thumbnail"),
    # Keep this catch-all slug route last. Any document slug must stay reachable, including
    # "upload" or "new": future fixed routes therefore use two segments (e.g. "new/upload/"
    # in ticket 025), which can never collide with "<slug>/".
    path("<slug:slug>/", vault.vault_detail, name="detail"),
]
