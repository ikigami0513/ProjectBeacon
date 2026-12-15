from django.urls import path

from documents.views import files

app_name = "documents"

urlpatterns = [
    # The only media routes of the project (D-014): no @login_not_required, ever.
    path("<slug:slug>/file/", files.document_file, name="file"),
    path("<slug:slug>/thumbnail/", files.document_thumbnail, name="thumbnail"),
]
