"""Testes dos serializers de inscrições."""

from datetime import date
from types import SimpleNamespace

import pytest
from freezegun import freeze_time

from apps.factories import InscricaoFactory
from apps.inscricoes.api.serializers import (
    InscricaoCadastroSerializer,
    InscricaoDetalheSerializer,
    InscricaoListagemSerializer,
    ParticipanteRedeSerializer,
    PoloElegivelSerializer,
)
from apps.inscricoes.constants import (
    Deficiencias,
    GrupoInscricao,
    ProblemasSaude,
    StatusInscricao,
    TipoEstudante,
)

pytestmark = pytest.mark.django_db


def test_serializer_basico_retorna_campos_e_choices(
    inscricao_factory,
) -> None:
    """O contrato básico expõe campos editáveis e status somente leitura."""
    inscricao = inscricao_factory()

    dados = InscricaoCadastroSerializer(inscricao).data

    assert dados["uuid"] == str(inscricao.uuid)
    assert dados["tipo_logradouro"] == "Rua"
    assert dados["status"] == StatusInscricao.RASCUNHO


def test_serializer_expoe_e_aceita_dados_de_participante_migrante(
    inscricao_factory,
) -> None:
    """Os campos de migração são expostos e graváveis no cadastro."""
    inscricao = inscricao_factory(
        participante_migrante_sem_cpf=True,
        registro_nacional_migratorio="RNM123",
    )
    serializer = InscricaoCadastroSerializer(
        data={
            "participante_migrante_sem_cpf": True,
            "registro_nacional_migratorio": "RNM456",
        },
        partial=True,
    )

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["participante_migrante_sem_cpf"] is True
    assert serializer.validated_data["registro_nacional_migratorio"] == (
        "RNM456"
    )
    dados = InscricaoCadastroSerializer(inscricao).data
    assert dados["participante_migrante_sem_cpf"] is True
    assert dados["registro_nacional_migratorio"] == "RNM123"


def test_serializer_basico_marca_status_e_metadados_como_somente_leitura(
    inscricao_factory,
) -> None:
    """Status não pode ser controlado pelo payload do cliente."""
    inscricao = inscricao_factory()
    serializer = InscricaoCadastroSerializer(
        inscricao,
        data={
            "tipo_estudante": TipoEstudante.ESTUDANTE_EXTERNO,
            "grupo": GrupoInscricao.ONZE_A_14_ANOS,
            "status": StatusInscricao.COMPLETA,
            "ativo": False,
        },
        partial=True,
    )

    assert serializer.is_valid(), serializer.errors
    assert "status" not in serializer.validated_data
    assert "ativo" not in serializer.validated_data


def test_serializer_deixa_validacao_lgpd_para_o_modelo() -> None:
    """O campo é gravável sem duplicar a regra de domínio no serializer."""
    serializer = InscricaoCadastroSerializer(
        data={"aceitou_termo_lgpd": False},
        partial=True,
    )

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["aceitou_termo_lgpd"] is False


def test_serializer_aceita_multiplas_deficiencias_e_problemas_de_saude() -> (
    None
):
    """As seleções múltiplas preservam todas as opções válidas."""
    serializer = InscricaoCadastroSerializer(
        data={
            "deficiencias": [Deficiencias.AUTISMO, Deficiencias.SURDOCEGUEIRA],
            "problemas_saude": [
                ProblemasSaude.ASMA_OU_BRONQUITE,
                ProblemasSaude.DIABETES,
            ],
        },
        partial=True,
    )

    assert serializer.is_valid(), serializer.errors
    assert serializer.validated_data["deficiencias"] == [
        Deficiencias.AUTISMO,
        Deficiencias.SURDOCEGUEIRA,
    ]
    assert serializer.validated_data["problemas_saude"] == [
        ProblemasSaude.ASMA_OU_BRONQUITE,
        ProblemasSaude.DIABETES,
    ]


def test_serializer_rejeita_opcao_invalida_em_selecao_multipla() -> None:
    """Cada item das listas precisa pertencer às choices do campo."""
    serializer = InscricaoCadastroSerializer(
        data={"deficiencias": [Deficiencias.AUTISMO, "INVALIDA"]},
        partial=True,
    )

    assert not serializer.is_valid()
    assert "deficiencias" in serializer.errors


def test_serializer_expoe_idade_somente_leitura(inscricao_factory) -> None:
    """A resposta devolve a idade calculada e ignora o valor enviado."""
    inscricao = inscricao_factory(data_nascimento=date(2015, 5, 19))

    with freeze_time("2026-05-18 12:00:00"):
        dados = InscricaoCadastroSerializer(inscricao).data
        detalhe = InscricaoDetalheSerializer(inscricao).data

    assert dados["idade"] == 10
    assert detalhe["idade"] == 10

    serializer = InscricaoCadastroSerializer(
        inscricao,
        data={"idade": 99},
        partial=True,
    )

    assert serializer.is_valid(), serializer.errors
    assert "idade" not in serializer.validated_data


def test_serializer_devolve_idade_nula_sem_nascimento(
    inscricao_factory,
) -> None:
    """Sem data de nascimento, o contrato devolve idade nula."""
    inscricao = inscricao_factory(data_nascimento=None)

    assert InscricaoCadastroSerializer(inscricao).data["idade"] is None


def test_serializer_detalhe_expoe_idade_por_extenso(inscricao_factory) -> None:
    """O detalhe devolve anos, meses e dias com flexão adequada."""
    inscricao = inscricao_factory(data_nascimento=date(2025, 9, 17))
    inscricao_idade_plural = inscricao_factory(
        data_nascimento=date(2025, 5, 19)
    )

    with freeze_time("2026-10-18 12:00:00"):
        detalhe = InscricaoDetalheSerializer(inscricao).data
        detalhe_idade_plural = InscricaoDetalheSerializer(
            inscricao_idade_plural
        ).data
        cadastro = InscricaoCadastroSerializer(inscricao).data

    assert detalhe["idade_detalhada"] == "1 ano, 1 mês e 1 dia"
    assert detalhe_idade_plural["idade_detalhada"] == (
        "1 ano, 4 meses e 29 dias"
    )
    assert "idade_detalhada" not in cadastro


def test_serializer_detalhe_devolve_idade_nula_sem_nascimento(
    inscricao_factory,
) -> None:
    """Sem data de nascimento, a idade por extenso é nula."""
    inscricao = inscricao_factory(data_nascimento=None)

    assert (
        InscricaoDetalheSerializer(inscricao).data["idade_detalhada"] is None
    )


def test_serializer_participante_expoe_idade() -> None:
    """A consulta da rede devolve a idade e a omite sem data."""
    participante = _participante_rede()

    with freeze_time("2026-10-16 12:00:00"):
        dados = ParticipanteRedeSerializer(participante).data

    assert dados["idade"] == 13
    assert dados["unidade_educacional"] == ""

    participante.data_nascimento = ""
    assert ParticipanteRedeSerializer(participante).data["idade"] is None


def test_serializer_participante_une_tipo_e_nome() -> None:
    """A unidade educacional sai como tipo seguido do nome."""
    participante = _participante_rede()
    participante.unidade_educacional = "EMEF Professora Teste"
    participante.unidade_educacional_codigo_eol = "094633"
    participante.unidade_educacional_tipo = "EMEF"

    dados = ParticipanteRedeSerializer(participante).data

    assert dados["unidade_educacional"] == "EMEF - EMEF Professora Teste"
    assert dados["unidade_educacional_codigo_eol"] == "094633"
    assert dados["unidade_educacional_tipo"] == "EMEF"

    participante.unidade_educacional_tipo = ""
    assert (
        ParticipanteRedeSerializer(participante).data["unidade_educacional"]
        == "EMEF Professora Teste"
    )


def _participante_rede() -> SimpleNamespace:
    """Monta o mínimo que o contrato da consulta da rede lê."""
    return SimpleNamespace(
        codigo_aluno=1,
        nome_aluno="Ana",
        data_nascimento="2013-10-16",
        nome_responsavel="",
        responsavel_nome_social="",
        cep="",
        tipo_logradouro="",
        logradouro="",
        numero="",
        complemento="",
        bairro="",
        cidade="",
        celular_responsavel="",
        telefone_contato_2="",
        email="",
        nome_turma="",
        ano="",
        unidade_educacional="",
        unidade_educacional_codigo_eol="",
        unidade_educacional_tipo="",
    )


def test_serializer_recebe_grupo_e_ignora_campos_derivados(
    inscricao_factory,
) -> None:
    """O contrato grava o grupo e ignora idade e aluno da rede."""
    inscricao = inscricao_factory(
        tipo_estudante=TipoEstudante.ESTUDANTE_DA_REDE,
        unidade_educacional="EMEI Teste - 094633",
        unidade_educacional_codigo_eol="094633",
        unidade_educacional_tipo="EMEI",
        nome_turma="7C",
        ano="7",
        pode_ir_embora_sozinho=False,
        responsavel_retirada="Maria",
        autoriza_uso_piscina=True,
    )

    dados = InscricaoCadastroSerializer(inscricao).data

    assert dados["unidade_educacional"] == "EMEI Teste - 094633"
    assert dados["unidade_educacional_codigo_eol"] == "094633"
    assert dados["unidade_educacional_tipo"] == "EMEI"
    assert dados["nome_turma"] == "7C"
    assert dados["ano"] == "7"
    assert dados["pode_ir_embora_sozinho"] is False
    assert dados["responsavel_retirada"] == "Maria"
    assert dados["autoriza_uso_piscina"] is True
    assert dados["aluno_rede_municipal"] is True

    serializer = InscricaoCadastroSerializer(
        inscricao,
        data={"idade": 99, "aluno_rede_municipal": False},
        partial=True,
    )

    assert serializer.is_valid(), serializer.errors
    assert "idade" not in serializer.validated_data
    assert "aluno_rede_municipal" not in serializer.validated_data


def test_serializer_detalhe_aninha_polo_e_edicao(
    inscricao_completa_factory,
) -> None:
    """O detalhe retorna UUID e nomes resumidos das relações."""
    inscricao = inscricao_completa_factory()

    dados = InscricaoDetalheSerializer(inscricao).data

    assert dados["polo"] == {
        "uuid": str(inscricao.polo.uuid),
        "nome_polo": inscricao.polo.nome_polo,
    }
    assert dados["edicao"] == {
        "uuid": str(inscricao.edicao.uuid),
        "nome": inscricao.edicao.nome,
    }


def test_serializer_listagem_expoe_nome_do_polo(
    inscricao_completa_factory,
) -> None:
    """A listagem oferece o identificador e o nome do polo."""
    inscricao = inscricao_completa_factory()

    dados = InscricaoListagemSerializer(inscricao).data

    assert str(dados["polo"]) == str(inscricao.polo.uuid)
    assert dados["polo_nome"] == inscricao.polo.nome_polo


@pytest.mark.parametrize(
    ("cpf_participante", "esperado"),
    [
        ("12345678912", "123.XXX.XXX-12"),
        ("123.456.789-12", "123.XXX.XXX-12"),
        ("", None),
        ("12345", None),
        ("１２３４５６７８９１２", None),
    ],
)
def test_serializer_listagem_expoe_cpf_responsavel_e_participante_anonimizado(
    inscricao_factory: type[InscricaoFactory],
    cpf_participante: str,
    esperado: str | None,
) -> None:
    inscricao = inscricao_factory.build(
        cpf="246.813.579-00", cpf_participante=cpf_participante
    )

    dados = InscricaoListagemSerializer(inscricao).data

    assert dados["cpf_participante_anonimizado"] == esperado
    assert dados["cpf"] == inscricao.cpf
    assert "cpf_participante" not in dados


def test_serializer_aceita_pergunta_nula_e_textos_vazios(
    inscricao_factory,
) -> None:
    """A pergunta aceita nulo. Nome e CPF aceitam texto vazio."""
    inscricao = inscricao_factory()
    serializer = InscricaoCadastroSerializer(
        inscricao,
        data={
            "responsavel_legal_realiza_inscricao": None,
            "responsavel_pela_inscricao_nome": "",
            "responsavel_pela_inscricao_cpf": "",
        },
        partial=True,
    )

    assert serializer.is_valid(), serializer.errors
    assert (
        serializer.validated_data["responsavel_legal_realiza_inscricao"]
        is None
    )
    assert serializer.validated_data["responsavel_pela_inscricao_nome"] == ""
    assert serializer.validated_data["responsavel_pela_inscricao_cpf"] == ""


def test_serializer_omite_responsavel_pela_inscricao(
    inscricao_factory,
) -> None:
    """Os três campos podem ficar de fora do payload."""
    inscricao = inscricao_factory()
    serializer = InscricaoCadastroSerializer(inscricao, data={}, partial=True)

    assert serializer.is_valid(), serializer.errors
    assert "responsavel_legal_realiza_inscricao" not in (
        serializer.validated_data
    )
    assert "responsavel_pela_inscricao_nome" not in serializer.validated_data
    assert "responsavel_pela_inscricao_cpf" not in serializer.validated_data


def test_serializer_detalhe_expoe_responsavel_pela_inscricao(
    inscricao_factory,
) -> None:
    """Cadastro e detalhe devolvem a pergunta e a identificação extra."""
    inscricao = inscricao_factory(
        responsavel_legal_realiza_inscricao=False,
        responsavel_pela_inscricao_nome="Tia Ana",
        responsavel_pela_inscricao_cpf="12345678909",
    )

    cadastro = InscricaoCadastroSerializer(inscricao).data
    detalhe = InscricaoDetalheSerializer(inscricao).data

    for dados in (cadastro, detalhe):
        assert dados["responsavel_legal_realiza_inscricao"] is False
        assert dados["responsavel_pela_inscricao_nome"] == "Tia Ana"
        assert dados["responsavel_pela_inscricao_cpf"] == "12345678909"


def test_serializer_listagem_nao_expoe_responsavel_pela_inscricao(
    inscricao_factory: type[InscricaoFactory],
) -> None:
    """A listagem não leva a pergunta nem a identificação extra."""
    dados = InscricaoListagemSerializer(inscricao_factory.build()).data

    assert "responsavel_legal_realiza_inscricao" not in dados
    assert "responsavel_pela_inscricao_nome" not in dados
    assert "responsavel_pela_inscricao_cpf" not in dados


def test_consulta_rede_nao_expoe_responsavel_pela_inscricao() -> None:
    """EOL e CPF compartilham um contrato sem quem realiza a inscrição."""
    dados = ParticipanteRedeSerializer(_participante_rede()).data

    assert "responsavel_legal_realiza_inscricao" not in dados
    assert "responsavel_pela_inscricao_nome" not in dados
    assert "responsavel_pela_inscricao_cpf" not in dados


def test_serializer_polo_elegivel_eh_somente_leitura(
    polo_factory,
) -> None:
    """O contrato de seleção retorna somente dados do polo."""
    polo = polo_factory()

    serializer = PoloElegivelSerializer(polo)

    assert serializer.data["nome_polo"] == polo.nome_polo
    assert set(serializer.fields) == {
        "uuid",
        "codigo_eol",
        "nome_polo",
        "dre_codigo_eol",
        "dre_nome",
    }
