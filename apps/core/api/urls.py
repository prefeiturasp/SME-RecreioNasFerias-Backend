"""Rotas HTTP do app `core`."""

from django.urls import path
from rest_framework.routers import DefaultRouter

from apps.core.api.views.auth import (
    LoginView,
    LogoutView,
    MeView,
    RefreshView,
    VerifyView,
)
from apps.core.api.views.cargos import CargosView
from apps.core.api.views.health import HealthCheckView
from apps.core.api.views.perfis import PerfisView
from apps.core.api.views.usuario_viewset import UsuarioViewSet

app_name = "core"

router = DefaultRouter()
router.register("servidores", UsuarioViewSet, basename="servidores")

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health"),
    path("perfis/", PerfisView.as_view(), name="perfis"),
    path("servidores/cargos/", CargosView.as_view(), name="servidores-cargos"),
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/token/refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("auth/token/verify/", VerifyView.as_view(), name="auth-verify"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    *router.urls,
]
