from django.contrib.auth import views as auth_views
from django.urls import path

from accounts import views

app_name = "accounts"

urlpatterns = [
    # LoginView is marked login_not_required by Django (D-012).
    path("login/", auth_views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    # LogoutView only accepts POST.
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("reader-preview/", views.reader_preview, name="reader_preview"),
]
