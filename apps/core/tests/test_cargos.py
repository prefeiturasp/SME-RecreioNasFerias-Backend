"""Testes do endpoint de consulta dos cargos de usuários."""

import pytest
from django.contrib.auth.models import Permission
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.models import Usuario
from apps.core.services import CargoService
from apps.integracoes.eol.exceptions import (
    EolConfigError,
    EolContratoError,
    EolIndisponivelError,
)

pytestmark = pytest.mark.django_db

URL_CARGOS = "/api/v1/servidores/cargos/"


@pytest.fixture
def cliente_com_permissao_de_consulta(
    api_client: APIClient,
    usuario: Usuario,
) -> APIClient:
    """Autentica usuário com permissão para visualizar usuários."""
    permissao = Permission.objects.get(
        content_type__app_label="core",
        codename="visualizar_usuarios",
    )
    usuario.user_permissions.add(permissao)
    api_client.force_authenticate(user=usuario)
    return api_client


def test_lista_cargos_do_catalogo_eol(
    cliente_com_permissao_de_consulta: APIClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retorna o payload de cargos recebido pelo serviço."""
    cargos = [{"codigoCargo": 123, "nomeCargo": "Teste"}]
    monkeypatch.setattr(CargoService, "listar_cargos", lambda _self: cargos)

    response = cliente_com_permissao_de_consulta.get(URL_CARGOS)

    assert response.status_code == status.HTTP_200_OK
    assert response.data == cargos


def test_catalogo_sem_cargos_retorna_lista_vazia(
    cliente_com_permissao_de_consulta: APIClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Retorna uma lista vazia quando a EOL não possui cargos."""
    monkeypatch.setattr(CargoService, "listar_cargos", lambda _self: None)

    response = cliente_com_permissao_de_consulta.get(URL_CARGOS)

    assert response.status_code == status.HTTP_200_OK
    assert response.data == []


@pytest.mark.parametrize(
    ("erro", "status_esperado"),
    [
        (EolConfigError("configuração"), status.HTTP_500_INTERNAL_SERVER_ERROR),
        (EolIndisponivelError("indisponível"), status.HTTP_502_BAD_GATEWAY),
        (EolContratoError("contrato"), status.HTTP_502_BAD_GATEWAY),
    ],
)
def test_consulta_de_cargos_expõe_falhas_da_eol(
    cliente_com_permissao_de_consulta: APIClient,
    monkeypatch: pytest.MonkeyPatch,
    erro: Exception,
    status_esperado: int,
) -> None:
    """Mapeia configuração e falhas externas para status explícitos."""
    def _falhar(_self: CargoService) -> None:
        raise erro

    monkeypatch.setattr(CargoService, "listar_cargos", _falhar)

    response = cliente_com_permissao_de_consulta.get(URL_CARGOS)

    assert response.status_code == status_esperado
    assert response.data == {"detalhe": str(erro)}
