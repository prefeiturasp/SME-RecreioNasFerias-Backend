"""Testes do modelo de inscrições."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError
from freezegun import freeze_time

from apps.inscricoes.constants import (
    GrupoInscricao,
    StatusInscricao,
    TipoEstudante,
)
from apps.inscricoes.models import Inscricao

pytestmark = pytest.mark.django_db


def test_modelo_define_choices_defaults_e_metadados(inscricao_factory) -> None:
    """O modelo expõe choices, defaults e campos comuns esperados."""
    inscricao = inscricao_factory()

    assert Inscricao._meta.get_field("grupo").choices == list(
        GrupoInscricao.choices
    )
    assert Inscricao._meta.get_field("status").choices == list(
        StatusInscricao.choices
    )
    assert inscricao.status == StatusInscricao.RASCUNHO
    assert inscricao.ativo is True
    assert inscricao.tipo_logradouro == "Rua"
    assert inscricao.uuid is not None
    assert inscricao.criado_em is not None
    assert inscricao.atualizado_em is not None


def test_modelo_str_usa_nome_ou_uuid(inscricao_factory) -> None:
    """A representação textual usa o nome e tem fallback para o UUID."""
    inscricao = inscricao_factory(nome_participante="Nome Teste")
    sem_nome = inscricao_factory(nome_participante="")

    assert str(inscricao) == "Nome Teste"
    assert str(sem_nome) == str(sem_nome.uuid)


def test_modelo_calcula_status_completo(inscricao_completa_factory) -> None:
    """Dados básicos completos resultam em status COMPLETA."""
    inscricao = inscricao_completa_factory()

    assert inscricao.pode_ser_completa is True
    assert inscricao.status == StatusInscricao.COMPLETA


@pytest.mark.parametrize(
    ("sai_sozinho", "status"),
    [(True, StatusInscricao.COMPLETA), (False, StatusInscricao.RASCUNHO)],
)
def test_status_sem_responsavel_pela_retirada(
    inscricao_completa_factory, sai_sozinho: bool, status: StatusInscricao
) -> None:
    inscricao = inscricao_completa_factory(
        pode_ir_embora_sozinho=sai_sozinho, responsavel_retirada=""
    )

    assert inscricao.status == status


def test_modelo_reverte_status_ao_limpar_campo_obrigatorio(
    inscricao_completa_factory,
) -> None:
    """A remoção de campo obrigatório reverte para RASCUNHO."""
    inscricao = inscricao_completa_factory()
    inscricao.tipo_logradouro = ""
    inscricao.save()

    assert inscricao.status == StatusInscricao.RASCUNHO


def test_modelo_rejeita_rascunho_sem_aceite_lgpd(inscricao_factory) -> None:
    """O aceite é obrigatório mesmo quando a inscrição permanece em rascunho."""
    inscricao = inscricao_factory.build(aceitou_termo_lgpd=False)

    with pytest.raises(ValidationError) as erro:
        inscricao.save()

    assert inscricao.status == StatusInscricao.RASCUNHO
    assert "aceitou_termo_lgpd" in erro.value.message_dict


def test_modelo_preserva_cancelamento_manual(
    inscricao_completa_factory,
) -> None:
    """Uma inscrição cancelada não é reclassificada em um save comum."""
    inscricao = inscricao_completa_factory()
    inscricao.status = StatusInscricao.CANCELADA
    inscricao.save()

    assert inscricao.status == StatusInscricao.CANCELADA


def test_modelo_expoe_idade_em_anos_cheios(inscricao_factory) -> None:
    """A inscrição deriva a idade em anos cheios da data de nascimento."""
    inscricao = inscricao_factory.build(data_nascimento=None)
    assert inscricao.idade is None

    inscricao.data_nascimento = date(2015, 5, 19)
    with freeze_time("2026-05-18 12:00:00"):
        assert inscricao.idade == 10


def test_modelo_indica_aluno_da_rede(inscricao_factory) -> None:
    """Estudante da rede marca aluno_rede_municipal; externo não marca."""
    rede = inscricao_factory.build(
        tipo_estudante=TipoEstudante.ESTUDANTE_DA_REDE
    )
    externo = inscricao_factory.build()

    assert rede.aluno_rede_municipal is True
    assert externo.aluno_rede_municipal is False


def test_modelo_rejeita_grupo_incompativel(inscricao_completa_factory) -> None:
    """Grupos infantis não podem pertencer a estudante externo."""
    with pytest.raises(ValidationError):
        inscricao_completa_factory(
            grupo=GrupoInscricao.BERCARIO_I,
            tipo_estudante=TipoEstudante.ESTUDANTE_EXTERNO,
        )


def test_modelo_responsavel_pela_inscricao_nasce_nulo_e_vazio(
    inscricao_factory,
    inscricao_completa_factory,
) -> None:
    """A pergunta nasce nula e a identificação extra nasce vazia."""
    inscricao = inscricao_factory()
    pergunta = Inscricao._meta.get_field("responsavel_legal_realiza_inscricao")

    assert pergunta.null is True
    assert pergunta.default is None
    assert inscricao.responsavel_legal_realiza_inscricao is None
    assert inscricao.responsavel_pela_inscricao_nome == ""
    assert inscricao.responsavel_pela_inscricao_cpf == ""

    completa = inscricao_completa_factory()

    assert completa.responsavel_legal_realiza_inscricao is None
    assert completa.status == StatusInscricao.COMPLETA


def test_modelo_rejeita_terceiro_sem_identificacao(
    inscricao_factory,
) -> None:
    """Não sem nome ou CPF impede gravar a inscrição."""
    with pytest.raises(ValidationError) as contexto:
        inscricao_factory(
            responsavel_legal_realiza_inscricao=False,
            responsavel_pela_inscricao_nome="   ",
            responsavel_pela_inscricao_cpf="",
        )

    assert "responsavel_pela_inscricao_nome" in contexto.value.message_dict
    assert "responsavel_pela_inscricao_cpf" in contexto.value.message_dict
