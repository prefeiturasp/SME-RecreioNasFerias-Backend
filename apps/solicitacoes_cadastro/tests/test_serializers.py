"""Testes dos serializers de solicitações de cadastro."""

import pytest
from django.utils import timezone

from apps.solicitacoes_cadastro.api.serializers import (
    SolicitacaoCadastroNaoServidorCreateSerializer,
    SolicitacaoCadastroNaoServidorSerializer,
    SolicitacaoCadastroNaoServidorUpdateSerializer,
)

pytestmark = pytest.mark.django_db


def _payload(cpf: str = "52998224725") -> dict[str, str]:
    return {
        "nome_completo": "Pessoa Exemplo",
        "cpf": cpf,
        "email": "pessoa@example.com",
        "dre_codigo": "108700",
        "unidade_codigo": "501685",
        "perfil_requerido": "USUARIO_UE",
    }


def test_serializer_de_entrada_valida_e_normaliza_cpf() -> None:
    serializer = SolicitacaoCadastroNaoServidorCreateSerializer(
        data=_payload("529.982.247-25")
    )

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["cpf"] == "52998224725"


@pytest.mark.parametrize(
    "alteracao",
    [
        {"cpf": "123"},
        {"perfil_requerido": "ADMINISTRADOR_COCEU"},
        {"email": "email-invalido"},
    ],
)
def test_serializer_de_entrada_rejeita_dados_invalidos(alteracao) -> None:
    payload = _payload()
    payload.update(alteracao)
    serializer = SolicitacaoCadastroNaoServidorCreateSerializer(data=payload)

    assert not serializer.is_valid()


def test_serializer_de_entrada_exige_todos_os_campos() -> None:
    serializer = SolicitacaoCadastroNaoServidorCreateSerializer(data={})

    assert not serializer.is_valid()
    assert set(serializer.errors) == set(_payload())


def test_serializer_de_leitura_expoe_somente_campos_read_only(
    solicitacao_factory,
) -> None:
    solicitacao = solicitacao_factory(
        perfil_requerido="USUARIO_UE",
        unidade_nome="Unidade de Teste",
        unidade_sigla_tipo_escola="EMEF",
    )

    serializer = SolicitacaoCadastroNaoServidorSerializer(solicitacao)

    assert serializer.data["uuid"] == str(solicitacao.uuid)
    assert serializer.data["cpf"] == solicitacao.cpf
    assert serializer.data["cpf_anonimizado"]
    assert serializer.data["perfil_requerido_label"] == "Rede Parceira"
    assert serializer.data["status_label"] == "Pendente de análise"
    assert serializer.data["sigla_tipo_escola"] == "EMEF"
    assert (
        serializer.data["nome_unidade_com_sigla_tipo_escola"]
        == "EMEF Unidade de Teste"
    )
    assert serializer.data["criado_em_label"] == timezone.localtime(
        solicitacao.criado_em
    ).strftime("%d/%m/%Y")
    assert set(serializer.data) == set(
        SolicitacaoCadastroNaoServidorSerializer.Meta.fields
    )


def test_serializer_de_leitura_formata_nome_sem_sigla(solicitacao_factory):
    solicitacao = solicitacao_factory(
        unidade_nome="Unidade sem sigla", unidade_sigla_tipo_escola=""
    )

    serializer = SolicitacaoCadastroNaoServidorSerializer(solicitacao)

    assert (
        serializer.data["nome_unidade_com_sigla_tipo_escola"]
        == "Unidade sem sigla"
    )


def test_serializer_de_atualizacao_aceita_apenas_perfil() -> None:
    serializer = SolicitacaoCadastroNaoServidorUpdateSerializer(
        data={"perfil_requerido": "GESTOR_POLO"}
    )

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data == {"perfil_requerido": "GESTOR_POLO"}


def test_serializer_de_atualizacao_rejeita_perfil_nao_permitido() -> None:
    serializer = SolicitacaoCadastroNaoServidorUpdateSerializer(
        data={"perfil_requerido": "ADMINISTRADOR_COCEU"}
    )

    assert not serializer.is_valid()
    assert "perfil_requerido" in serializer.errors


def test_serializer_de_atualizacao_exige_perfil_em_patch_vazio() -> None:
    serializer = SolicitacaoCadastroNaoServidorUpdateSerializer(
        data={}, partial=True
    )

    assert not serializer.is_valid()
    assert "perfil_requerido" in serializer.errors
