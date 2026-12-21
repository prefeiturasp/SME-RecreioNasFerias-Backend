"""Testes das validações do domínio de solicitações de cadastro."""

import pytest
from django.core.exceptions import ValidationError

from apps.integracoes.eol.port import DadosUnidadeEol
from apps.solicitacoes_cadastro.constants import MENSAGEM_CPF_JA_EXISTE
from apps.solicitacoes_cadastro.models import SolicitacaoCadastroNaoServidor
from apps.solicitacoes_cadastro.validators import (
    validar_cpf_disponivel,
    validar_perfil_requerido,
    validar_solicitacao_cadastro,
    validar_unidade_da_dre,
)

pytestmark = pytest.mark.django_db


def _dados_unidade(**alteracoes) -> DadosUnidadeEol:
    dados = {
        "nome": "Unidade de Teste",
        "codigo_eol": "501685",
        "sigla_tipo_escola": "MOVA",
        "nome_dre": "DRE Teste",
        "sigla_dre": "DRE - T",
        "codigo_dre": "108700",
        "email": "",
        "telefone": "",
        "cep": "01000-000",
        "tipo_logradouro": "Rua",
        "logradouro": "Teste",
        "bairro": "Centro",
        "numero": "1",
        "complemento": "",
        "municipio": "São Paulo",
        "uf": "SP",
    }
    dados.update(alteracoes)
    return DadosUnidadeEol(**dados)


def test_cpf_disponivel_quando_nao_existe(cpf_valido) -> None:
    assert validar_cpf_disponivel(cpf_valido()) is None


def test_cpf_duplicado_em_usuario_e_rejeitado(cpf_valido, usuario) -> None:
    cpf = cpf_valido()
    usuario.cpf = cpf
    usuario.save(update_fields=["cpf"])

    with pytest.raises(ValidationError) as erro:
        validar_cpf_disponivel(cpf)

    assert MENSAGEM_CPF_JA_EXISTE in erro.value.messages


def test_cpf_duplicado_em_solicitacao_e_rejeitado(
    cpf_valido, solicitacao_factory
) -> None:
    cpf = cpf_valido()
    solicitacao_factory(cpf=cpf)

    with pytest.raises(ValidationError) as erro:
        validar_cpf_disponivel(cpf)

    assert MENSAGEM_CPF_JA_EXISTE in erro.value.messages


def test_cpf_da_propria_solicitacao_e_ignorado(solicitacao_factory) -> None:
    solicitacao = solicitacao_factory()

    assert (
        validar_cpf_disponivel(solicitacao.cpf, solicitacao=solicitacao)
        is None
    )


def test_cpf_formatado_de_usuario_e_comparado_sem_pontuacao(
    cpf_valido, usuario, monkeypatch
) -> None:
    cpf = cpf_valido()
    cpf_formatado = f"{cpf[:3]}.{cpf[3:6]}.{cpf[6:9]}-{cpf[9:]}"
    usuario.cpf = cpf_formatado

    class ConsultaUsuarioFake:
        def values_list(self, *_args, **_kwargs):
            return [usuario.cpf]

    monkeypatch.setattr(
        "apps.solicitacoes_cadastro.validators.Usuario.objects.exclude",
        lambda **_kwargs: ConsultaUsuarioFake(),
    )

    with pytest.raises(ValidationError):
        validar_cpf_disponivel(cpf)


def test_perfil_permitido_e_aceito() -> None:
    assert validar_perfil_requerido("GESTOR_POLO") is None


def test_perfil_nao_permitido_e_rejeitado() -> None:
    with pytest.raises(ValidationError, match="Perfil de acesso inválido"):
        validar_perfil_requerido("ADMINISTRADOR_COCEU")


def test_unidade_vinculada_a_dre_e_aceita() -> None:
    assert (
        validar_unidade_da_dre(
            _dados_unidade(),
            codigo_eol="501685",
            codigo_dre="108700",
        )
        is None
    )


@pytest.mark.parametrize(
    "unidade,codigo_eol,codigo_dre",
    [
        (None, "501685", "108700"),
        (_dados_unidade(), "000001", "108700"),
        (_dados_unidade(), "501685", "108800"),
    ],
)
def test_unidade_ausente_ou_de_outra_dre_e_rejeitada(
    unidade, codigo_eol, codigo_dre
) -> None:
    with pytest.raises(ValidationError):
        validar_unidade_da_dre(
            unidade,
            codigo_eol=codigo_eol,
            codigo_dre=codigo_dre,
        )


def test_validar_solicitacao_local_aceita_instancia_valida(
    solicitacao_factory,
) -> None:
    solicitacao = solicitacao_factory()

    assert validar_solicitacao_cadastro(solicitacao) is None


def test_validar_solicitacao_rejeita_cpf_invalido() -> None:
    solicitacao = SolicitacaoCadastroNaoServidor(
        nome_completo="Pessoa Teste",
        cpf="123",
        email="pessoa@example.com",
        dre_codigo="108700",
        dre_nome="DRE Teste",
        unidade_codigo="501685",
        unidade_nome="Unidade Teste",
        perfil_requerido="USUARIO_UE",
    )

    with pytest.raises(ValidationError) as erro:
        validar_solicitacao_cadastro(solicitacao)

    assert "cpf" in erro.value.message_dict
