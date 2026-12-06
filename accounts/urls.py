from django.urls import path

from . import views

urlpatterns = [
    path("session", views.session_view, name="session"),
    path("login", views.login_view, name="login"),
    path("logout", views.logout_view, name="logout"),
]
