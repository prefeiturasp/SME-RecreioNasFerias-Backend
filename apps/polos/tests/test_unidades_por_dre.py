"""Testes da consulta de unidades escolares por DRE."""

import pytest
from rest_framework import status

from apps.integracoes.eol.exceptions import (
    EolConfigError,
    EolContratoError,
    EolIndisponivelError,
)
from apps.integracoes.eol.port import UnidadeEol
from apps.polos.services.polo_service import PoloService

URL = "/api/v1/polos/unidades-da-dre/"


def _unidade() -> UnidadeEol:
    """Monta a unidade normalizada da consulta por DRE."""
    return UnidadeEol(
        codigo_eol="000256",
        nome_escola="Wilma Alvarenga",
        sigla_tipo_escola="EMEF",
        nome_dre="DRE Itaquera",
        sigla_dre="DRE-IQ",
        codigo_dre="108200",
    )


def test_service_lista_unidades_por_dre_pela_porta_eol() -> None:
    """O serviço encaminha o código da DRE à porta EOL."""
    unidades = (_unidade(),)

    class FakeEol:
        """Porta EOL mínima para a listagem por DRE."""

        def __init__(self) -> None:
            self.codigo_dre_recebido = None

        def listar_unidades_por_dre(self, codigo_dre):
            self.codigo_dre_recebido = codigo_dre
            return unidades

    eol = FakeEol()

    resultado = PoloService(eol=eol).listar_unidades_por_dre("108200")

    assert resultado == unidades
    assert eol.codigo_dre_recebido == "108200"


def test_endpoint_lista_unidades_da_dre_sem_autenticacao(
    api_client,
    monkeypatch,
) -> None:
    """Serializa as seis propriedades do contrato para acesso público."""
    recebido = None
    unidade = _unidade()

    def _listar(_self, codigo_dre):
        nonlocal recebido
        recebido = codigo_dre
        return (unidade,)

    monkeypatch.setattr(PoloService, "listar_unidades_por_dre", _listar)

    response = api_client.get(URL, {"codigo_dre": "108200"})

    assert response.status_code == status.HTTP_200_OK
    assert recebido == "108200"
    assert response.data == [
        {
            "codigo_eol": "000256",
            "nome_escola": "Wilma Alvarenga",
            "sigla_tipo_escola": "EMEF",
            "nome_dre": "DRE Itaquera",
            "sigla_dre": "DRE-IQ",
            "codigo_dre": "108200",
        }
    ]


def test_endpoint_rejeita_codigo_dre_ausente(api_client) -> None:
    """Retorna 400 quando não foi informado o código da DRE."""
    response = api_client.get(URL)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {"detalhe": "Informe o código EOL da DRE."}


@pytest.mark.parametrize(
    ("erro", "status_esperado"),
    [
        (EolConfigError("config"), status.HTTP_500_INTERNAL_SERVER_ERROR),
        (EolIndisponivelError("indisponivel"), status.HTTP_502_BAD_GATEWAY),
        (EolContratoError("contrato"), status.HTTP_502_BAD_GATEWAY),
    ],
)
def test_endpoint_trata_erros_da_integracao(
    api_client,
    monkeypatch,
    erro,
    status_esperado,
) -> None:
    """Mapeia configuração para 500 e falhas EOL para 502."""

    def _falhar(_self, codigo_dre):
        raise erro

    monkeypatch.setattr(PoloService, "listar_unidades_por_dre", _falhar)

    response = api_client.get(URL, {"codigo_dre": "108200"})

    assert response.status_code == status_esperado
    assert response.data == {"detalhe": str(erro)}
