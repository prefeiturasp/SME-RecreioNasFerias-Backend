"""Testes dos endpoints de solicitações de cadastro."""

import pytest
from django.core.cache import cache
from django.core.exceptions import ValidationError
from rest_framework import status

from apps.integracoes.eol.exceptions import EolIndisponivelError
from apps.solicitacoes_cadastro.api.views import (
    SolicitacaoCadastroNaoServidorViewSet,
)
from apps.solicitacoes_cadastro.constants import (
    MENSAGEM_CPF_JA_EXISTE,
    MENSAGEM_FALHA_SOLICITACAO,
)

pytestmark = pytest.mark.django_db

URL = "/api/v1/solicitacoes-cadastro/nao-servidor/"


@pytest.fixture(autouse=True)
def limpar_cache_throttle():
    """Isola cada teste do contador compartilhado de requisições."""
    cache.clear()


def payload(cpf="52998224725"):
    return {
        "nome_completo": "Pessoa Exemplo",
        "cpf": cpf,
        "email": "pessoa@example.com",
        "dre_codigo": "108700",
        "unidade_codigo": "501685",
        "perfil_requerido": "USUARIO_UE",
    }


def test_lista_exige_autenticacao(api_client):
    response = api_client.get(URL)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.data["detalhe"] == (
        "Credenciais de autenticacao nao foram informadas."
    )


@pytest.mark.parametrize("perfil", ["ADMINISTRADOR_COCEU", "GESTOR_DICEU"])
def test_perfis_de_gestao_podem_listar_solicitacoes(
    cliente_com_perfil, solicitacao_factory, perfil
):
    solicitacao = solicitacao_factory()
    client, _ = cliente_com_perfil(perfil)

    response = client.get(URL)

    assert response.status_code == status.HTTP_200_OK
    assert response.data["results"][0]["uuid"] == str(solicitacao.uuid)


def test_lista_aplica_filtros_informados(
    cliente_com_perfil, solicitacao_factory
):
    solicitacao = solicitacao_factory(
        nome_completo="Ana Pessoa",
        dre_codigo="108700",
        unidade_codigo="501685",
    )
    solicitacao_factory(
        nome_completo="Outra Pessoa",
        dre_codigo="108900",
        unidade_codigo="093971",
    )
    client, _ = cliente_com_perfil("ADMINISTRADOR_COCEU")

    response = client.get(
        URL,
        {
            "nome": "Ana",
            "status": "pendente_analise",
            "dre_codigo": "108700",
            "unidade_codigo": "501685",
            "data_solicitacao": solicitacao.criado_em.date().isoformat(),
        },
    )

    assert response.status_code == status.HTTP_200_OK
    assert [item["uuid"] for item in response.data["results"]] == [
        str(solicitacao.uuid)
    ]


def test_gestor_polo_nao_pode_listar(cliente_com_perfil):
    client, _ = cliente_com_perfil("GESTOR_POLO")

    response = client.get(URL)

    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_criacao_publica_retorna_sucesso(api_client, monkeypatch):
    class ServiceFake:
        def criar(self, **dados):
            self.dados = dados
            return object()

    monkeypatch.setattr(
        SolicitacaoCadastroNaoServidorViewSet, "service_class", ServiceFake
    )
    response = api_client.post(URL, payload("529.982.247-25"), format="json")

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data == {"detail": "Solicitação enviada com sucesso."}


def test_criacao_invalida_retorna_mensagem_generica(api_client):
    response = api_client.post(URL, payload("123"), format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["detail"] == MENSAGEM_FALHA_SOLICITACAO
    assert "cpf" in response.data["erros"]


def test_cpf_existente_retorna_mensagem_de_conta_existente(
    api_client, monkeypatch
):
    class ServiceFake:
        def criar(self, **_dados):
            raise ValidationError(MENSAGEM_CPF_JA_EXISTE)

    monkeypatch.setattr(
        SolicitacaoCadastroNaoServidorViewSet, "service_class", ServiceFake
    )
    response = api_client.post(URL, payload(), format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["detalhe"] == MENSAGEM_CPF_JA_EXISTE


def test_erro_de_validacao_de_dominio_usa_mensagem_generica(
    api_client, monkeypatch
):
    class ServiceFake:
        def criar(self, **_dados):
            raise ValidationError("Falha de validação interna")

    monkeypatch.setattr(
        SolicitacaoCadastroNaoServidorViewSet, "service_class", ServiceFake
    )
    response = api_client.post(URL, payload(), format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data["detalhe"] == MENSAGEM_FALHA_SOLICITACAO


def test_falha_eol_retorna_502(api_client, monkeypatch):
    class ServiceFake:
        def criar(self, **_dados):
            raise EolIndisponivelError()

    monkeypatch.setattr(
        SolicitacaoCadastroNaoServidorViewSet, "service_class", ServiceFake
    )
    response = api_client.post(URL, payload(), format="json")

    assert response.status_code == status.HTTP_502_BAD_GATEWAY
    assert response.data["detalhe"] == MENSAGEM_FALHA_SOLICITACAO


def test_falha_interna_retorna_500(api_client, monkeypatch):
    class ServiceFake:
        def criar(self, **_dados):
            raise RuntimeError("detalhe privado")

    monkeypatch.setattr(
        SolicitacaoCadastroNaoServidorViewSet, "service_class", ServiceFake
    )
    response = api_client.post(URL, payload(), format="json")

    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    assert response.data["detalhe"] == MENSAGEM_FALHA_SOLICITACAO


def test_throttle_responde_429_com_mensagem_publica(api_client, monkeypatch):
    def bloquear(self, request, view):
        return False

    monkeypatch.setattr(
        "rest_framework.throttling.ScopedRateThrottle.allow_request", bloquear
    )
    monkeypatch.setattr(
        "rest_framework.throttling.ScopedRateThrottle.wait", lambda _self: 5
    )
    response = api_client.post(URL, payload(), format="json")

    assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert str(response.data["detalhe"]).startswith(MENSAGEM_FALHA_SOLICITACAO)


def test_retrieve_disponivel_para_gestor_diceu(
    cliente_com_perfil, solicitacao_factory
):
    solicitacao = solicitacao_factory()
    client, _ = cliente_com_perfil("GESTOR_DICEU")

    response = client.get(f"{URL}{solicitacao.uuid}/")

    assert response.status_code == status.HTTP_200_OK
    assert response.data["cpf"] == solicitacao.cpf


def test_retrieve_nao_disponivel_para_gestor_polo(
    cliente_com_perfil, solicitacao_factory
):
    solicitacao = solicitacao_factory()
    client, _ = cliente_com_perfil("GESTOR_POLO")

    response = client.get(f"{URL}{solicitacao.uuid}/")

    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_retrieve_uuid_inexistente_retorna_404(cliente_com_perfil):
    client, _ = cliente_com_perfil("ADMINISTRADOR_COCEU")

    response = client.get(f"{URL}00000000-0000-0000-0000-000000000000/")

    assert response.status_code == status.HTTP_404_NOT_FOUND


def test_update_altera_perfil_com_administrador(
    cliente_com_perfil, solicitacao_factory
):
    solicitacao = solicitacao_factory()
    client, _ = cliente_com_perfil("ADMINISTRADOR_COCEU")

    response = client.patch(
        f"{URL}{solicitacao.uuid}/",
        {"perfil_requerido": "GESTOR_POLO"},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    solicitacao.refresh_from_db()
    assert solicitacao.perfil_requerido == "GESTOR_POLO"


def test_gestor_diceu_nao_pode_atualizar(
    cliente_com_perfil, solicitacao_factory
):
    solicitacao = solicitacao_factory()
    client, _ = cliente_com_perfil("GESTOR_DICEU")

    response = client.patch(
        f"{URL}{solicitacao.uuid}/",
        {"perfil_requerido": "GESTOR_POLO"},
        format="json",
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN


def test_update_rejeita_perfil_nao_permitido(
    cliente_com_perfil, solicitacao_factory
):
    solicitacao = solicitacao_factory()
    client, _ = cliente_com_perfil("ADMINISTRADOR_COCEU")

    response = client.patch(
        f"{URL}{solicitacao.uuid}/",
        {"perfil_requerido": "ADMINISTRADOR_COCEU"},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_update_exige_perfil(cliente_com_perfil, solicitacao_factory):
    solicitacao = solicitacao_factory()
    client, _ = cliente_com_perfil("ADMINISTRADOR_COCEU")

    response = client.patch(f"{URL}{solicitacao.uuid}/", {}, format="json")

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_put_atualiza_perfil(cliente_com_perfil, solicitacao_factory):
    solicitacao = solicitacao_factory()
    client, _ = cliente_com_perfil("ADMINISTRADOR_COCEU")

    response = client.put(
        f"{URL}{solicitacao.uuid}/",
        {"perfil_requerido": "GESTOR_POLO"},
        format="json",
    )

    assert response.status_code == status.HTTP_200_OK
    solicitacao.refresh_from_db()
    assert solicitacao.perfil_requerido == "GESTOR_POLO"
