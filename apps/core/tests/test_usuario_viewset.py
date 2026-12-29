"""Testes unitários do ViewSet de usuários."""

import pytest
from django.db.models.query import QuerySet
from rest_framework import status
from rest_framework.test import APIRequestFactory

from apps.core.api.views.usuario_viewset import (
    UsuarioViewSet,
    _resposta_erro_eol,
)
from apps.core.models import Usuario
from apps.factories import UsuarioFactory
from apps.integracoes.eol.exceptions import EolError


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("filtro_status", "status_esperado"),
    [("ativo", True), ("inativo", False)],
)
def test_listagem_filtra_usuarios_por_status(
    filtro_status: str,
    status_esperado: bool,
) -> None:
    """A listagem aplica o filtro de status enviado na query string."""
    esperado = UsuarioFactory.create(
        rf="RF-STATUS-1",
        is_active=status_esperado,
    )
    outro = UsuarioFactory.create(
        rf="RF-STATUS-2",
        is_active=not status_esperado,
    )
    view = UsuarioViewSet()
    view.action_map = {"get": "list"}
    view.action = "list"
    view.request = view.initialize_request(
        APIRequestFactory().get(
            "/api/v1/servidores/",
            {"status": filtro_status},
        )
    )

    resultado = list(view.get_queryset())

    assert esperado in resultado
    assert outro not in resultado


def test_get_queryset_fora_da_listagem_retorna_queryset_vazio() -> None:
    """A view não consulta usuários para ações que não sejam listagem."""
    view = UsuarioViewSet()
    view.action = "consulta"
    view.request = APIRequestFactory().get("/api/v1/servidores/")

    resultado = view.get_queryset()

    assert isinstance(resultado, QuerySet)
    assert resultado.model is Usuario
    assert not resultado.exists()


def test_erro_eol_generico_retorna_bad_gateway() -> None:
    """Falhas EOL sem tradução específica são respondidas como HTTP 502."""
    erro = EolError("falha inesperada")

    resposta = _resposta_erro_eol(erro)

    assert resposta.status_code == status.HTTP_502_BAD_GATEWAY
    assert resposta.data == {"detalhe": "falha inesperada"}


def test_create_devolve_erro_da_eol(monkeypatch: pytest.MonkeyPatch) -> None:
    """Traduz erro do serviço ao cadastrar servidor."""
    erro = EolError("falha inesperada")

    class ServicoComErro:
        def criar(self, **_dados: str) -> Usuario:
            raise erro

    monkeypatch.setattr(UsuarioViewSet, "service_class", ServicoComErro)
    view = UsuarioViewSet()
    view.action_map = {"post": "create"}
    requisicao = view.initialize_request(
        APIRequestFactory().post(
            "/api/v1/servidores/",
            {"rf": "1234567", "tipo_perfil": "GESTOR_DICEU"},
            format="json",
        )
    )

    resposta = view.create(requisicao)

    assert resposta.status_code == status.HTTP_502_BAD_GATEWAY
    assert resposta.data == {"detalhe": "falha inesperada"}
