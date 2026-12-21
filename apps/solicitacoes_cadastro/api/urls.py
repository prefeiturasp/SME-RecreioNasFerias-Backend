"""Rotas HTTP de solicitações de cadastro."""

from rest_framework.routers import DefaultRouter

from apps.solicitacoes_cadastro.api.views import (
    SolicitacaoCadastroNaoServidorViewSet,
)

app_name = "solicitacoes_cadastro"

router = DefaultRouter()
router.register(
    "solicitacoes-cadastro/nao-servidor",
    SolicitacaoCadastroNaoServidorViewSet,
    basename="solicitacoes-nao-servidor",
)

urlpatterns = router.urls
