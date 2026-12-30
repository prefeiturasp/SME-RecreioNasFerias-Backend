"""Testes do modelo de solicitação de cadastro."""

import pytest
from django.db import IntegrityError, transaction

from apps.solicitacoes_cadastro.constants import StatusSolicitacao
from apps.solicitacoes_cadastro.models import SolicitacaoCadastroNaoServidor

pytestmark = pytest.mark.django_db


def test_modelo_persiste_status_eh_servidor_e_timestamps(
    solicitacao_factory,
) -> None:
    solicitacao = solicitacao_factory()

    assert solicitacao.status == StatusSolicitacao.PENDENTE_ANALISE
    assert solicitacao.eh_servidor is False
    assert solicitacao.criado_em is not None
    assert solicitacao.atualizado_em is not None
    assert solicitacao.uuid is not None


def test_modelo_str_retorna_nome_e_status(solicitacao_factory) -> None:
    solicitacao = solicitacao_factory(nome_completo="Pessoa Exemplo")

    assert str(solicitacao) == "Pessoa Exemplo - Pendente de análise"


def test_modelo_nao_permite_cpf_duplicado_no_banco(
    solicitacao_factory,
) -> None:
    solicitacao = solicitacao_factory()
    duplicada = SolicitacaoCadastroNaoServidor(
        nome_completo="Outra Pessoa",
        cpf=solicitacao.cpf,
        email="outra@example.com",
        dre_codigo="108700",
        dre_nome="DRE Teste",
        unidade_codigo="501685",
        unidade_nome="Unidade Teste",
        perfil_requerido="USUARIO_UE",
    )

    with pytest.raises(IntegrityError), transaction.atomic():
        SolicitacaoCadastroNaoServidor.objects.bulk_create([duplicada])
