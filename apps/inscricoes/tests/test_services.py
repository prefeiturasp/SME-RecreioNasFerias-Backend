"""Testes dos casos de uso de inscrições."""

from collections.abc import Callable
from datetime import date
from typing import Any, cast

import pytest
from django.core.exceptions import ValidationError
from freezegun import freeze_time

from apps.edicoes.constants import StatusEdicao
from apps.inscricoes.constants import (
    GrupoInscricao,
    SituacaoInscricaoEstudante,
    StatusInscricao,
    TipoEstudante,
)
from apps.inscricoes.exceptions import InscricaoExistenteError
from apps.inscricoes.models import Inscricao
from apps.inscricoes.services.inscricao_service import InscricaoService
from apps.inscricoes.validators import (
    MENSAGEM_CODIGO_EOL_OBRIGATORIO,
    MENSAGEM_CPF_NAO_ENCONTRADO,
    MENSAGEM_CPF_OBRIGATORIO,
    MENSAGEM_EOL_NAO_ENCONTRADO,
)
from apps.integracoes.eol.adapter import EolAdapter
from apps.integracoes.eol.port import AlunoEol, EolPort
from apps.polos.constants import GestaoPolo, StatusPolo, TipoPolo

pytestmark = pytest.mark.django_db


def test_service_lista_obtem_e_filtra_inscricoes(
    inscricao_completa_factory,
) -> None:
    """O serviço lista, obtém e combina filtros da tela."""
    esperado = inscricao_completa_factory(
        nome_participante="Alice Teste",
        codigo_eol="1234567",
        cpf="11111111111",
        cpf_participante="154.308.972-58",
    )
    inscricao_completa_factory(
        edicao=esperado.edicao,
        nome_participante="Outro participante",
        codigo_eol="7654321",
        cpf="22222222222",
    )
    service = InscricaoService()

    assert list(service.listar()) == [
        Inscricao.objects.get(nome_participante="Outro participante"),
        esperado,
    ]
    assert list(
        service.listar(
            tipo_estudante=TipoEstudante.ESTUDANTE_EXTERNO,
            polo=esperado.polo.uuid,
            codigo_eol=" 1234567 ",
            cpf="111111",
            cpf_participante="154.3",
            nome_participante="alice",
            grupo=GrupoInscricao.ONZE_A_14_ANOS,
            status=StatusInscricao.COMPLETA,
        )
    ) == [esperado]
    assert service.obter(esperado.uuid) == esperado


def test_service_cria_inscricao_com_status_rascunho(inscricao_factory, edicao_factory) -> None:
    """A criação delega ao modelo e permite rascunhos."""
    inscricao = InscricaoService().criar(
        tipo_estudante=TipoEstudante.ESTUDANTE_EXTERNO,
        grupo=GrupoInscricao.ONZE_A_14_ANOS,
        aceitou_termo_lgpd=True,
        edicao=edicao_factory(inscricoes_inicio=date.today(), inscricoes_fim=date.today()),
    )

    assert inscricao.pk is not None
    assert inscricao.status == StatusInscricao.RASCUNHO
    assert Inscricao.objects.filter(pk=inscricao.pk).exists()


def test_service_atualiza_e_ignora_campos_protegidos(
    inscricao_factory,
) -> None:
    """A atualização ignora UUID, status e ativo enviados pelo cliente."""
    inscricao = inscricao_factory(nome_participante="Antes")
    uuid_original = inscricao.uuid

    atualizada = InscricaoService().atualizar(
        inscricao,
        nome_participante="Depois",
        uuid="00000000-0000-0000-0000-000000000000",
        status=StatusInscricao.COMPLETA,
        ativo=False,
    )

    assert atualizada.uuid == uuid_original
    assert atualizada.nome_participante == "Depois"
    assert atualizada.status == StatusInscricao.RASCUNHO
    assert atualizada.ativo is True


def test_service_snapshot_usa_cpf_do_responsavel_quando_nao_ha_outros_ids(
    inscricao_factory,
) -> None:
    """O snapshot identifica o responsável se EOL e CPF do aluno estiverem vazios."""
    inscricao = inscricao_factory.build(
        codigo_eol=" ",
        cpf_participante=" ",
        cpf=" 12345678901 ",
        nome_participante="Participante sem outro identificador",
    )

    snapshot = InscricaoService()._extrair_snapshot_participante(inscricao)

    assert snapshot["inscricao_uuid"] == str(inscricao.uuid)
    assert snapshot["participante_nome"] == inscricao.nome_participante
    assert snapshot["participante_identificador"] == "12345678901"
    assert snapshot["participante_identificador_tipo"] == "CPF_RESPONSAVEL"


@pytest.mark.parametrize("codigo_eol", [None, "", "   "])
def test_service_existe_inscricao_por_codigo_eol_rejeita_valor_vazio(
    codigo_eol: str | None,
) -> None:
    """A consulta direta valida EOL vazio antes de consultar inscrições."""
    with pytest.raises(ValidationError) as contexto:
        InscricaoService().existe_inscricao_por_codigo_eol(codigo_eol)

    assert contexto.value.message_dict == {
        "codigo_eol": ["Informe um código EOL válido."]
    }


def test_service_cancela_e_reativa_recalculando_status(
    inscricao_completa_factory,
) -> None:
    """Cancelamento é manual e reativação recalcula a completude."""
    inscricao = inscricao_completa_factory()
    service = InscricaoService()

    cancelada = service.cancelar(inscricao)
    assert cancelada.status == StatusInscricao.CANCELADA

    cancelada.tipo_logradouro = ""
    cancelada.save()
    assert cancelada.status == StatusInscricao.CANCELADA

    reativada = service.reativar(cancelada)
    assert reativada.status == StatusInscricao.RASCUNHO


def test_service_exclui_inscricao(inscricao_factory) -> None:
    """O serviço pode excluir uma inscrição."""
    inscricao = inscricao_factory()

    inscricao.delete()

    assert not Inscricao.objects.filter(pk=inscricao.pk).exists()


def test_service_lista_polos_elegiveis_filtra_dre(
    inscricao_completa_factory,
    polo_factory,
    definicao_polo_factory,
) -> None:
    """Traz polos ativos oficiais da edição vigente e filtra por DRE."""
    inscricao = inscricao_completa_factory()
    esperado = inscricao.polo
    outro = polo_factory(dre_codigo_eol="999999")
    definicao_polo_factory(
        polo=outro,
        edicao=inscricao.edicao,
        tipo=TipoPolo.OFICIAL,
    )
    inativo = polo_factory(dre_codigo_eol=esperado.dre_codigo_eol)
    inativo.status = StatusPolo.INATIVO
    inativo.save()
    definicao_polo_factory(
        polo=inativo,
        edicao=inscricao.edicao,
        tipo=TipoPolo.OFICIAL,
    )

    with freeze_time("2099-01-01 12:00:00"):
        resultado = InscricaoService().listar_polos_elegiveis(
            esperado.dre_codigo_eol
        )

    assert list(resultado) == [esperado]


def test_service_lista_somente_oficial_da_edicao_com_inscricoes_abertas(
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
) -> None:
    """Reserva e oficial de outra edição ficam de fora da edição vigente."""
    vigente = edicao_factory(
        nome="Edição com inscrições abertas",
        data_inicio=date(2099, 6, 1),
        data_fim=date(2099, 6, 30),
        inscricoes_inicio=date(2099, 5, 1),
        inscricoes_fim=date(2099, 6, 15),
    )
    anterior = edicao_factory(
        nome="Edição anterior",
        data_inicio=date(2099, 1, 1),
        data_fim=date(2099, 1, 31),
        inscricoes_inicio=date(2098, 12, 1),
        inscricoes_fim=date(2099, 1, 31),
    )
    dre = "108200"
    oficial = polo_factory(dre_codigo_eol=dre, nome_polo="Polo Oficial")
    antigo = polo_factory(dre_codigo_eol=dre, nome_polo="Polo Antigo")
    reserva = polo_factory(dre_codigo_eol=dre, nome_polo="Polo Reserva")
    definicao_polo_factory(polo=oficial, edicao=vigente, tipo=TipoPolo.OFICIAL)
    definicao_polo_factory(polo=antigo, edicao=anterior, tipo=TipoPolo.OFICIAL)
    definicao_polo_factory(polo=reserva, edicao=vigente, tipo=TipoPolo.RESERVA)

    with freeze_time("2099-06-10 12:00:00"):
        resultado = InscricaoService().listar_polos_elegiveis(dre)

    assert list(resultado) == [oficial]


def test_service_lista_polos_oficiais_de_gestao_direta_e_parceira(
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
) -> None:
    """Direta e parceira entram se o polo é oficial na edição vigente."""
    edicao = edicao_factory()
    dre = "108100"
    direta = polo_factory(
        gestao=GestaoPolo.DIRETA,
        dre_codigo_eol=dre,
        nome_polo="Polo Direta",
    )
    parceira = polo_factory(
        gestao=GestaoPolo.PARCEIRA,
        dre_codigo_eol=dre,
        nome_polo="Polo Parceira",
    )
    definicao_polo_factory(polo=direta, edicao=edicao, tipo=TipoPolo.OFICIAL)
    definicao_polo_factory(polo=parceira, edicao=edicao, tipo=TipoPolo.OFICIAL)

    with freeze_time("2099-01-15 12:00:00"):
        resultado = InscricaoService().listar_polos_elegiveis(dre)

    assert list(resultado) == [direta, parceira]


def test_service_lista_polos_oficiais_sem_periodo_nem_dre(
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
) -> None:
    """Oficial entra com inscrições fechadas ou polo inativo; os demais não."""
    encerrada = edicao_factory(
        nome="Edição encerrada",
        data_inicio=date(2090, 1, 1),
        data_fim=date(2090, 1, 31),
        inscricoes_inicio=date(2089, 12, 1),
        inscricoes_fim=date(2090, 1, 31),
    )
    outra = edicao_factory(
        nome="Outra edição encerrada",
        data_inicio=date(2091, 3, 1),
        data_fim=date(2091, 3, 31),
        inscricoes_inicio=date(2091, 2, 1),
        inscricoes_fim=date(2091, 3, 31),
    )
    oficial = polo_factory(nome_polo="Polo Oficial Fechado")
    inativo = polo_factory(nome_polo="Polo Oficial Inativo")
    inativo.status = StatusPolo.INATIVO
    inativo.save()
    reserva = polo_factory(nome_polo="Polo Reserva")
    pendente = polo_factory(nome_polo="Polo Pendente")
    repetido = polo_factory(nome_polo="Polo Oficial Repetido")
    definicao_polo_factory(
        polo=oficial, edicao=encerrada, tipo=TipoPolo.OFICIAL
    )
    definicao_polo_factory(
        polo=inativo, edicao=encerrada, tipo=TipoPolo.OFICIAL
    )
    definicao_polo_factory(
        polo=reserva, edicao=encerrada, tipo=TipoPolo.RESERVA
    )
    definicao_polo_factory(
        polo=pendente, edicao=encerrada, tipo=TipoPolo.PENDENTE
    )
    definicao_polo_factory(
        polo=repetido, edicao=encerrada, tipo=TipoPolo.OFICIAL
    )
    definicao_polo_factory(polo=repetido, edicao=outra, tipo=TipoPolo.OFICIAL)

    with freeze_time("2099-06-10 12:00:00"):
        resultado = list(InscricaoService().listar_polos_oficiais())

    assert resultado == [oficial, inativo, repetido]


def test_service_respeita_os_limites_do_periodo_de_inscricoes(
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
) -> None:
    """Limites das inscrições entram; o dia seguinte fica de fora."""
    edicao = edicao_factory(
        data_inicio=date(2099, 1, 1),
        data_fim=date(2099, 2, 28),
        inscricoes_inicio=date(2099, 1, 1),
        inscricoes_fim=date(2099, 1, 31),
    )
    polo = polo_factory()
    definicao_polo_factory(polo=polo, edicao=edicao, tipo=TipoPolo.OFICIAL)
    service = InscricaoService()
    dre = polo.dre_codigo_eol

    with freeze_time("2099-01-01 12:00:00"):
        assert list(service.listar_polos_elegiveis(dre)) == [polo]
    with freeze_time("2099-01-31 12:00:00"):
        assert list(service.listar_polos_elegiveis(dre)) == [polo]
    with freeze_time("2099-02-01 12:00:00"):
        assert list(service.listar_polos_elegiveis(dre)) == []


class _PortaParticipante:
    """Porta falsa que registra a consulta e devolve um resultado fixo."""

    def __init__(self, resultado: object) -> None:
        """Guarda o valor que ``consultar_participante`` vai devolver."""
        self.resultado = resultado
        self.chamadas: list[str] = []

    def consultar_participante(self, codigo_eol: str) -> object:
        """Registra o código e devolve o resultado configurado."""
        self.chamadas.append(codigo_eol)
        return self.resultado

    def consultar_participante_por_cpf(self, cpf: str) -> object:
        """Registra o CPF e devolve o resultado configurado."""
        self.chamadas.append(cpf)
        return self.resultado


def test_service_cria_adaptador_eol_quando_nao_injetado() -> None:
    """A integração concreta nasce só quando a porta não foi injetada."""
    service = InscricaoService()

    assert service._eol is None
    assert isinstance(service.eol, EolAdapter)
    assert service._eol is service.eol


def test_service_consulta_participante_encontrado() -> None:
    """Porta com participante devolve o mesmo objeto."""
    marca = object()
    porta = _PortaParticipante(marca)
    service = InscricaoService(eol=cast(EolPort, porta))

    obtido = service.consultar_participante_por_eol("6034178")

    assert obtido is marca
    assert porta.chamadas == ["6034178"]


def test_service_recusa_codigo_eol_em_branco() -> None:
    """Código vazio ou só com espaços não chama a porta."""
    porta = _PortaParticipante(object())
    service = InscricaoService(eol=cast(EolPort, porta))

    with pytest.raises(ValidationError) as vazio:
        service.consultar_participante_por_eol("   ")
    with pytest.raises(ValidationError) as ausente:
        service.consultar_participante_por_eol(None)

    assert vazio.value.message_dict["codigo_eol"] == [
        MENSAGEM_CODIGO_EOL_OBRIGATORIO
    ]
    assert ausente.value.message_dict["codigo_eol"] == [
        MENSAGEM_CODIGO_EOL_OBRIGATORIO
    ]
    assert porta.chamadas == []


def test_service_recusa_eol_nao_encontrado() -> None:
    """Lista vazia da porta vira a mensagem da história."""
    porta = _PortaParticipante(None)
    service = InscricaoService(eol=cast(EolPort, porta))

    with pytest.raises(ValidationError) as contexto:
        service.consultar_participante_por_eol("000")

    assert contexto.value.message_dict["codigo_eol"] == [
        MENSAGEM_EOL_NAO_ENCONTRADO
    ]
    assert porta.chamadas == ["000"]


def test_service_recusa_codigo_eol_com_inscricao_na_edicao_vigente(
    edicao_factory,
    inscricao_factory,
) -> None:
    """Código já inscrito impede consulta externa à EOL."""
    with freeze_time("2026-07-10 12:00:00"):
        edicao = edicao_factory(
            data_inicio=date(2026, 7, 15),
            data_fim=date(2026, 7, 31),
            inscricoes_inicio=date(2026, 7, 1),
            inscricoes_fim=date(2026, 7, 14),
            status=StatusEdicao.ATIVA,
        )
        inscricao_factory(edicao=edicao, codigo_eol="6034178")
        porta = _PortaParticipante(object())
        service = InscricaoService(eol=cast(EolPort, porta))

        with pytest.raises(InscricaoExistenteError) as contexto:
            service.consultar_participante_por_eol(" 6034178 ")

    assert str(contexto.value) == (
        "Já existe uma inscrição para este participante na edição vigente."
    )
    assert porta.chamadas == []


def test_service_consulta_eol_da_propria_inscricao(
    edicao_factory,
    inscricao_factory,
) -> None:
    """A edição ignora a própria inscrição e consulta a EOL."""
    marca = object()
    with freeze_time("2026-07-10 12:00:00"):
        edicao = edicao_factory(
            data_inicio=date(2026, 7, 15),
            data_fim=date(2026, 7, 31),
            inscricoes_inicio=date(2026, 7, 1),
            inscricoes_fim=date(2026, 7, 14),
            status=StatusEdicao.ATIVA,
        )
        inscricao = inscricao_factory(edicao=edicao, codigo_eol="6034178")
        porta = _PortaParticipante(marca)
        service = InscricaoService(eol=cast(EolPort, porta))

        obtido = service.consultar_participante_por_eol(
            "6034178",
            str(inscricao.uuid),
        )

    assert obtido is marca
    assert porta.chamadas == ["6034178"]


def test_service_recusa_eol_de_outra_inscricao_na_edicao(
    edicao_factory,
    inscricao_factory,
) -> None:
    """Outra inscrição com o mesmo código continua impedindo a consulta."""
    with freeze_time("2026-07-10 12:00:00"):
        edicao = edicao_factory(
            data_inicio=date(2026, 7, 15),
            data_fim=date(2026, 7, 31),
            inscricoes_inicio=date(2026, 7, 1),
            inscricoes_fim=date(2026, 7, 14),
            status=StatusEdicao.ATIVA,
        )
        inscricao_factory(edicao=edicao, codigo_eol="6034178")
        atual = inscricao_factory(edicao=edicao, codigo_eol="1111111")
        porta = _PortaParticipante(object())
        service = InscricaoService(eol=cast(EolPort, porta))

        with pytest.raises(InscricaoExistenteError):
            service.consultar_participante_por_eol(
                "6034178",
                str(atual.uuid),
            )

    assert porta.chamadas == []


def test_service_consulta_participante_por_cpf_encontrado() -> None:
    """Porta com participante devolve o mesmo objeto."""
    marca = object()
    porta = _PortaParticipante(marca)
    service = InscricaoService(eol=cast(EolPort, porta))

    obtido = service.consultar_participante_por_cpf("  12345678909  ")

    assert obtido is marca
    assert porta.chamadas == ["12345678909"]


def test_service_recusa_cpf_em_branco() -> None:
    """CPF vazio ou só com espaços não chama a porta."""
    porta = _PortaParticipante(object())
    service = InscricaoService(eol=cast(EolPort, porta))

    with pytest.raises(ValidationError) as vazio:
        service.consultar_participante_por_cpf("   ")
    with pytest.raises(ValidationError) as ausente:
        service.consultar_participante_por_cpf(None)

    assert vazio.value.message_dict["cpf"] == [MENSAGEM_CPF_OBRIGATORIO]
    assert ausente.value.message_dict["cpf"] == [MENSAGEM_CPF_OBRIGATORIO]
    assert porta.chamadas == []


def test_service_recusa_cpf_nao_encontrado() -> None:
    """Lista vazia da porta vira a mensagem de CPF não encontrado."""
    porta = _PortaParticipante(None)
    service = InscricaoService(eol=cast(EolPort, porta))

    with pytest.raises(ValidationError) as contexto:
        service.consultar_participante_por_cpf("000")

    assert contexto.value.message_dict["cpf"] == [MENSAGEM_CPF_NAO_ENCONTRADO]
    assert porta.chamadas == ["000"]


def test_service_inscricao_retorna_erro_nao_ha_edicao_com_inscricoes_abertas() -> None:
    """A criação delega ao modelo e permite rascunhos."""
    
    porta = _PortaParticipante(None)

    inscricao = InscricaoService(eol=cast(EolPort, porta))

    with pytest.raises(ValidationError) as contexto:
        inscricao.criar()
        
    assert contexto.value.message_dict["edicao"] == ["Não há edição com inscrições abertas."]


class _PortaAlunosCpf:
    """Porta falsa que devolve a lista de alunos do CPF."""

    def __init__(self, alunos: tuple[AlunoEol, ...]) -> None:
        """Guarda os alunos e registra o CPF consultado."""
        self.alunos = alunos
        self.chamadas: list[str] = []

    def listar_alunos_por_cpf_responsavel(
        self,
        cpf: str,
    ) -> tuple[AlunoEol, ...]:
        """Registra o CPF e devolve a lista configurada."""
        self.chamadas.append(cpf)
        return self.alunos


def _aluno(
    *,
    codigo_aluno: int = 6034178,
    nome_aluno: str = "ANNA JULIA ARAUJO SA",
    data_nascimento: str = "2013-10-16",
) -> AlunoEol:
    """Monta um aluno normalizado só com os campos usados na listagem."""
    return AlunoEol(
        codigo_aluno=codigo_aluno,
        tipo_turno=0,
        ano_letivo=2026,
        nome_aluno=nome_aluno,
        nome_social_aluno="",
        codigo_situacao_matricula=1,
        situacao_matricula="Ativo",
        data_situacao="",
        data_nascimento=data_nascimento,
        numero_aluno_chamada="",
        codigo_turma=1,
        nome_responsavel="SAMARA LIMA ARAUJO",
        tipo_responsavel="",
        celular_responsavel="",
        data_atualizacao_contato="",
        codigo_tipo_turma=0,
        turma_nome="",
        etapa_ensino="",
        ciclo_ensino="",
        desc_etapa_ensino="",
        desc_ciclo_ensino="",
        data_atualizacao_tabela="",
    )


def _edicao_vigente(edicao_factory: Callable[..., Any]) -> Any:
    """Cria a edição ativa usada pelos testes de situação."""
    return edicao_factory(
        data_inicio=date(2026, 7, 15),
        data_fim=date(2026, 7, 31),
        inscricoes_inicio=date(2026, 7, 1),
        inscricoes_fim=date(2026, 7, 14),
    )


def test_service_lista_estudante_unico_disponivel() -> None:
    """Estudante sem inscrição fica disponível e o CPF vai limpo à porta."""
    porta = _PortaAlunosCpf((_aluno(),))
    service = InscricaoService(eol=cast(EolPort, porta))

    estudantes = service.listar_estudantes_por_cpf_responsavel(
        "  12345678909  "
    )

    assert porta.chamadas == ["12345678909"]
    assert len(estudantes) == 1
    assert estudantes[0].codigo_eol == "6034178"
    assert estudantes[0].nome_participante == "ANNA JULIA ARAUJO SA"
    assert estudantes[0].data_nascimento == "2013-10-16"
    assert estudantes[0].inscricao_uuid is None
    assert estudantes[0].status is None
    assert estudantes[0].situacao == (
        SituacaoInscricaoEstudante.DISPONIVEL.label
    )
    assert estudantes[0].selecionavel is True


def test_service_deduplica_o_mesmo_codigo_eol() -> None:
    """Repetições do mesmo código EOL permanecem um único estudante."""
    porta = _PortaAlunosCpf(
        (
            _aluno(nome_aluno="Primeiro", data_nascimento="2010-01-01"),
            _aluno(nome_aluno="Segundo", data_nascimento="2011-02-02"),
        )
    )
    service = InscricaoService(eol=cast(EolPort, porta))

    estudantes = service.listar_estudantes_por_cpf_responsavel("12345678909")

    assert len(estudantes) == 1
    assert estudantes[0].nome_participante == "Primeiro"
    assert estudantes[0].data_nascimento == "2010-01-01"
    assert estudantes[0].selecionavel is True


def test_service_lista_estudantes_distintos_na_ordem_da_eol() -> None:
    """Códigos diferentes entram todos, na ordem da primeira ocorrência."""
    porta = _PortaAlunosCpf(
        (
            _aluno(codigo_aluno=10, nome_aluno="Primeiro"),
            _aluno(codigo_aluno=20, nome_aluno="Segundo"),
            _aluno(codigo_aluno=10, nome_aluno="Primeiro de novo"),
        )
    )
    service = InscricaoService(eol=cast(EolPort, porta))

    estudantes = service.listar_estudantes_por_cpf_responsavel("12345678909")

    assert [estudante.codigo_eol for estudante in estudantes] == [
        "10",
        "20",
    ]
    assert [estudante.nome_participante for estudante in estudantes] == [
        "Primeiro",
        "Segundo",
    ]


def test_service_ignora_codigo_eol_zero() -> None:
    """Código ausente ou zero não conta como estudante vinculado."""
    porta = _PortaAlunosCpf(
        (_aluno(codigo_aluno=0), _aluno(codigo_aluno=6034178))
    )
    service = InscricaoService(eol=cast(EolPort, porta))

    estudantes = service.listar_estudantes_por_cpf_responsavel("12345678909")

    assert [estudante.codigo_eol for estudante in estudantes] == ["6034178"]


def test_service_recusa_cpf_em_branco_na_listagem_de_estudantes() -> None:
    """CPF vazio ou ausente não consulta a EOL."""
    porta = _PortaAlunosCpf((_aluno(),))
    service = InscricaoService(eol=cast(EolPort, porta))

    with pytest.raises(ValidationError) as vazio:
        service.listar_estudantes_por_cpf_responsavel("   ")
    with pytest.raises(ValidationError) as ausente:
        service.listar_estudantes_por_cpf_responsavel(None)

    assert vazio.value.message_dict["cpf"] == [MENSAGEM_CPF_OBRIGATORIO]
    assert ausente.value.message_dict["cpf"] == [MENSAGEM_CPF_OBRIGATORIO]
    assert porta.chamadas == []


def test_service_recusa_cpf_sem_estudante_util() -> None:
    """Lista vazia ou só com código zero responde CPF não encontrado."""
    vazia = _PortaAlunosCpf(())
    service = InscricaoService(eol=cast(EolPort, vazia))

    with pytest.raises(ValidationError) as sem_aluno:
        service.listar_estudantes_por_cpf_responsavel("000")

    assert sem_aluno.value.message_dict["cpf"] == [MENSAGEM_CPF_NAO_ENCONTRADO]
    assert vazia.chamadas == ["000"]

    zerada = _PortaAlunosCpf((_aluno(codigo_aluno=0),))
    service = InscricaoService(eol=cast(EolPort, zerada))
    with pytest.raises(ValidationError) as sem_codigo:
        service.listar_estudantes_por_cpf_responsavel("000")

    assert sem_codigo.value.message_dict["cpf"] == [
        MENSAGEM_CPF_NAO_ENCONTRADO
    ]


def test_service_marca_inscricao_rascunho(
    edicao_factory,
    inscricao_factory,
) -> None:
    """Rascunho na edição vigente bloqueia a seleção e devolve o uuid."""
    with freeze_time("2026-07-10 12:00:00"):
        edicao = _edicao_vigente(edicao_factory)
        inscricao = inscricao_factory(
            edicao=edicao,
            codigo_eol="6034178",
        )
        porta = _PortaAlunosCpf((_aluno(),))
        service = InscricaoService(eol=cast(EolPort, porta))

        estudantes = service.listar_estudantes_por_cpf_responsavel(
            "12345678909"
        )

    assert inscricao.status == StatusInscricao.RASCUNHO
    assert estudantes[0].inscricao_uuid == str(inscricao.uuid)
    assert estudantes[0].status == StatusInscricao.RASCUNHO
    assert estudantes[0].situacao == SituacaoInscricaoEstudante.RASCUNHO.label
    assert estudantes[0].selecionavel is False


def test_service_marca_inscricao_completa(
    edicao_factory,
    inscricao_completa_factory,
) -> None:
    """Inscrição completa na edição vigente fica como realizada."""
    with freeze_time("2026-07-10 12:00:00"):
        edicao = _edicao_vigente(edicao_factory)
        inscricao = inscricao_completa_factory(
            edicao=edicao,
            codigo_eol="6034178",
        )
        porta = _PortaAlunosCpf((_aluno(),))
        service = InscricaoService(eol=cast(EolPort, porta))

        estudantes = service.listar_estudantes_por_cpf_responsavel(
            "12345678909"
        )

    assert inscricao.status == StatusInscricao.COMPLETA
    assert estudantes[0].inscricao_uuid == str(inscricao.uuid)
    assert estudantes[0].status == StatusInscricao.COMPLETA
    assert estudantes[0].situacao == (
        SituacaoInscricaoEstudante.REALIZADA.label
    )
    assert estudantes[0].selecionavel is False


def test_service_marca_inscricao_cancelada_como_realizada(
    edicao_factory,
    inscricao_completa_factory,
) -> None:
    """Cancelada continua ocupando a edição e não pode ser selecionada."""
    with freeze_time("2026-07-10 12:00:00"):
        edicao = _edicao_vigente(edicao_factory)
        inscricao = inscricao_completa_factory(
            edicao=edicao,
            codigo_eol="6034178",
        )
        inscricao.status = StatusInscricao.CANCELADA
        inscricao.save()
        porta = _PortaAlunosCpf((_aluno(),))
        service = InscricaoService(eol=cast(EolPort, porta))

        estudantes = service.listar_estudantes_por_cpf_responsavel(
            "12345678909"
        )

    assert estudantes[0].inscricao_uuid == str(inscricao.uuid)
    assert estudantes[0].status == StatusInscricao.CANCELADA
    assert estudantes[0].situacao == (
        SituacaoInscricaoEstudante.REALIZADA.label
    )
    assert estudantes[0].selecionavel is False


def test_service_ignora_inscricao_fora_da_edicao_vigente(
    edicao_factory,
    inscricao_factory,
) -> None:
    """Inscrição de edição que não está ativa deixa o estudante disponível."""
    with freeze_time("2026-06-01 12:00:00"):
        edicao = edicao_factory(
            data_inicio=date(2026, 8, 1),
            data_fim=date(2026, 8, 31),
            inscricoes_inicio=date(2026, 7, 1),
            inscricoes_fim=date(2026, 7, 20),
        )
        inscricao_factory(edicao=edicao, codigo_eol="6034178")
        porta = _PortaAlunosCpf((_aluno(),))
        service = InscricaoService(eol=cast(EolPort, porta))

        estudantes = service.listar_estudantes_por_cpf_responsavel(
            "12345678909"
        )

    assert estudantes[0].inscricao_uuid is None
    assert estudantes[0].status is None
    assert estudantes[0].selecionavel is True


def test_service_prefere_inscricao_completa_sobre_rascunho(
    edicao_factory,
    inscricao_factory,
    inscricao_completa_factory,
) -> None:
    """Completa prevalece mesmo quando o rascunho foi gravado depois."""
    with freeze_time("2026-07-10 12:00:00"):
        edicao = _edicao_vigente(edicao_factory)
        completa = inscricao_completa_factory(
            edicao=edicao,
            codigo_eol="6034178",
        )
        inscricao_factory(edicao=edicao, codigo_eol="6034178")
        porta = _PortaAlunosCpf((_aluno(),))
        service = InscricaoService(eol=cast(EolPort, porta))

        estudantes = service.listar_estudantes_por_cpf_responsavel(
            "12345678909"
        )

    assert estudantes[0].inscricao_uuid == str(completa.uuid)
    assert estudantes[0].status == StatusInscricao.COMPLETA
    assert estudantes[0].selecionavel is False
