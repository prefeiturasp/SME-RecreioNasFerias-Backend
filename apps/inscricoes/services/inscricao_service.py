"""Casos de uso e consultas do domínio de inscrições."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.core.constants import TipoOperacaoAuditoria
from apps.core.services.auditoria_service import (
    HistoricoAlteracoesService,
    contexto_auditoria,
)
from apps.core.services.envia_email_service import EnviaEmailService
from apps.core.utils.cpf import formatar_cpf
from apps.definicoes_polos.constants import TipoPolo
from apps.edicoes.constants import StatusEdicao
from apps.edicoes.services.edicao_service import EdicaoService
from apps.inscricoes.constants import (
    SituacaoInscricaoEstudante,
    StatusInscricao,
)
from apps.inscricoes.exceptions import InscricaoExistenteError
from apps.inscricoes.models import Inscricao
from apps.inscricoes.validators import (
    MENSAGEM_CODIGO_EOL_OBRIGATORIO,
    MENSAGEM_CPF_NAO_ENCONTRADO,
    MENSAGEM_CPF_OBRIGATORIO,
    MENSAGEM_EOL_NAO_ENCONTRADO,
    MENSAGEM_INSCRICAO_EOL_EXISTENTE,
)
from apps.integracoes.eol.adapter import EolAdapter
from apps.integracoes.eol.port import AlunoEol, EolPort, ParticipanteRedeEol
from apps.polos.constants import StatusPolo
from apps.polos.models import Polo

_PRIORIDADE_STATUS_INSCRICAO: dict[str, int] = {
    StatusInscricao.COMPLETA: 0,
    StatusInscricao.RASCUNHO: 1,
    StatusInscricao.CANCELADA: 2,
}


@dataclass(frozen=True, slots=True)
class EstudanteCpfResponsavel:
    """Estudante distinto do CPF, com a situação na edição vigente."""

    codigo_eol: str
    nome_participante: str
    data_nascimento: str
    inscricao_uuid: str | None
    status: str | None
    situacao: str
    selecionavel: bool


def _situacao_estudante(status: str | None) -> tuple[str, bool]:
    """Traduz o status persistido para o rótulo e a permissão de seleção."""
    if status is None:
        return SituacaoInscricaoEstudante.DISPONIVEL.label, True
    if status == StatusInscricao.RASCUNHO:
        return SituacaoInscricaoEstudante.RASCUNHO.label, False
    return SituacaoInscricaoEstudante.REALIZADA.label, False


def _prefere_inscricao(nova: Inscricao, atual: Inscricao) -> bool:
    """Indica se a nova inscrição prevalece sobre a já escolhida."""
    return _PRIORIDADE_STATUS_INSCRICAO.get(
        nova.status, 99
    ) < _PRIORIDADE_STATUS_INSCRICAO.get(atual.status, 99)


def _estudantes_distintos(
    alunos: tuple[AlunoEol, ...],
) -> tuple[AlunoEol, ...]:
    """Mantém a primeira ocorrência de cada código EOL útil."""
    vistos: dict[str, AlunoEol] = {}
    for aluno in alunos:
        codigo = str(aluno.codigo_aluno).strip()
        if not codigo or codigo == "0":
            continue
        vistos.setdefault(codigo, aluno)
    return tuple(vistos.values())


def _com_situacao(
    aluno: AlunoEol,
    inscricao: Inscricao | None,
) -> EstudanteCpfResponsavel:
    """Anexa uuid, status e rótulo da inscrição ao estudante da EOL."""
    status = None if inscricao is None else inscricao.status
    situacao, selecionavel = _situacao_estudante(status)
    uuid = None if inscricao is None else str(inscricao.uuid)
    return EstudanteCpfResponsavel(
        codigo_eol=str(aluno.codigo_aluno),
        nome_participante=aluno.nome_aluno,
        data_nascimento=aluno.data_nascimento,
        inscricao_uuid=uuid,
        status=status,
        situacao=situacao,
        selecionavel=selecionavel,
    )


class InscricaoService:
    """Orquestra cadastro, edição, cancelamento e consultas de inscrições."""

    LABELS_HISTORICO_INSCRICAO: dict[str, str] = {
        "uuid": "UUID",
        "edicao": "Edição",
        "polo": "Polo de inscrição",
        "tipo_estudante": "Tipo de estudante",
        "grupo": "Grupo",
        "status": "Status",
        "codigo_eol": "Código EOL",
        "cpf": "CPF do responsável",
        "cpf_participante": "CPF do participante",
        "nome_participante": "Nome do participante",
        "data_nascimento": "Data de nascimento",
        "responsavel_nome": "Nome do responsável",
        "responsavel_nome_social": "Nome social do responsável",
        "cep": "CEP",
        "tipo_logradouro": "Tipo de logradouro",
        "logradouro": "Logradouro",
        "numero": "Número",
        "complemento": "Complemento",
        "bairro": "Bairro",
        "cidade": "Cidade",
        "telefone_contato_1": "Telefone de contato 1",
        "telefone_contato_2": "Telefone de contato 2",
        "email": "E-mail",
        "dre_codigo_eol": "Código EOL da DRE",
        "dre_nome": "Nome da DRE",
        "possui_deficiencia": "Possui deficiência?",
        "deficiencias": "Possui deficiência(s)?",
        "outra_deficiencia": "Especifique a outra deficiência",
        "possui_problema_saude": "Possui problema de saúde?",
        "problemas_saude": "Possui problema(s) de saúde?",
        "outro_problema_saude": "Especifique o outro problema de saúde",
        "usuario_medicacao_ou_tratamento_continuo": (
            "Usuário de medicação ou tratamento contínuo?"
        ),
        "medicacao_ou_tratamento_continuo": "Medicação ou tratamento contínuo",
        "possui_restricao_medicamento_pronto_atendimento": (
            "Possui restrição de medicamento em pronto atendimento?"
        ),
        "restricao_medicamento_pronto_atendimento": (
            "Especifique a restrição de medicamento em pronto atendimento"
        ),
        "possui_convenio_medico": "Possui convênio médico?",
        "convenio_medico": "Especifique o convênio médico",
        "tipo_escola": "Tipo de escola",
        "unidade_educacional": "Unidade educacional do participante",
        "unidade_educacional_codigo_eol": "Código EOL da unidade educacional",
        "unidade_educacional_tipo": "Tipo da unidade educacional",
        "nome_turma": "Turma",
        "ano": "Ano",
        "pode_ir_embora_sozinho": "Pode ir embora sozinho?",
        "responsavel_retirada": "Responsável por retirar na saída",
        "autoriza_uso_piscina": "Autoriza uso da piscina?",
        "ativo": "Ativo",
        "criado_em": "Criado em",
        "atualizado_em": "Atualizado em",
    }

    CAMPOS_IGNORADOS_HISTORICO_INSCRICAO: set[str] = {
        "criado_em",
        "atualizado_em",
    }

    def __init__(self, eol: EolPort | None = None) -> None:
        """Inicializa o serviço adiando a criação da integração EOL."""
        self._eol = eol

    def _extrair_snapshot_participante(self, inscricao: Inscricao) -> dict[str, Any]:
        """Captura a identificação da inscrição e do participante no momento da ação."""

        codigo_eol = str(getattr(inscricao, "codigo_eol", "") or "").strip()
        cpf_participante = str(
            getattr(inscricao, "cpf_participante", "") or ""
        ).strip()
        # CPF do responsável pelo participante.
        cpf = str(getattr(inscricao, "cpf", "") or "").strip()
        if codigo_eol:
            identificador = codigo_eol
            identificador_tipo = "CODIGO_EOL"
        elif cpf_participante:
            identificador = cpf_participante
            identificador_tipo = "CPF_PARTICIPANTE"
        elif cpf:
            identificador = cpf
            identificador_tipo = "CPF_RESPONSAVEL"
        else:
            identificador = str(inscricao.uuid)
            identificador_tipo = "INSCRICAO_UUID"

        return {
            "inscricao_uuid": str(inscricao.uuid),
            "participante_nome": inscricao.nome_participante or "",
            "participante_identificador": identificador,
            "participante_identificador_tipo": identificador_tipo,
        }

    @property
    def eol(self) -> EolPort:
        """Cria a integração EOL apenas quando ela é efetivamente usada."""
        if self._eol is None:
            self._eol = EolAdapter()
        return self._eol

    def consultar_participante_por_eol(
        self,
        codigo_eol: str | None,
        inscricao_uuid: str | None = None,
    ) -> ParticipanteRedeEol:
        """Consulta o participante da rede pelo código EOL."""
        codigo = (codigo_eol or "").strip()
        if not codigo:
            raise ValidationError(
                {"codigo_eol": MENSAGEM_CODIGO_EOL_OBRIGATORIO}
            )
        if self.existe_inscricao_por_codigo_eol(codigo, inscricao_uuid):
            raise InscricaoExistenteError(MENSAGEM_INSCRICAO_EOL_EXISTENTE)
        participante = self.eol.consultar_participante(codigo)
        if participante is None:
            raise ValidationError({"codigo_eol": MENSAGEM_EOL_NAO_ENCONTRADO})
        return participante

    def consultar_participante_por_cpf(
        self,
        cpf: str | None,
    ) -> ParticipanteRedeEol:
        """Consulta o participante da rede pelo CPF do responsável."""
        documento = (cpf or "").strip()
        if not documento:
            raise ValidationError({"cpf": MENSAGEM_CPF_OBRIGATORIO})
        participante = self.eol.consultar_participante_por_cpf(documento)
        if participante is None:
            raise ValidationError({"cpf": MENSAGEM_CPF_NAO_ENCONTRADO})
        return participante

    def listar_estudantes_por_cpf_responsavel(
        self,
        cpf: str | None,
    ) -> tuple[EstudanteCpfResponsavel, ...]:
        """Lista estudantes distintos do CPF e a situação na edição vigente.

        O mesmo código EOL entra uma vez, na primeira ocorrência. Código
        ausente ou zero é ignorado. Sem estudante útil, o CPF não foi
        encontrado. A inscrição anexada segue a mesma edição usada para
        impedir duplicidade na consulta por código EOL.
        """
        documento = (cpf or "").strip()
        if not documento:
            raise ValidationError({"cpf": MENSAGEM_CPF_OBRIGATORIO})
        alunos = _estudantes_distintos(
            self.eol.listar_alunos_por_cpf_responsavel(documento)
        )
        if not alunos:
            raise ValidationError({"cpf": MENSAGEM_CPF_NAO_ENCONTRADO})
        inscricoes = self._inscricoes_vigentes_por_codigo(
            tuple(str(aluno.codigo_aluno) for aluno in alunos)
        )
        return tuple(
            _com_situacao(aluno, inscricoes.get(str(aluno.codigo_aluno)))
            for aluno in alunos
        )

    def _inscricoes_vigentes_por_codigo(
        self,
        codigos: tuple[str, ...],
    ) -> dict[str, Inscricao]:
        """Escolhe a inscrição que prevalece na edição vigente, por EOL."""
        hoje = timezone.localdate()
        encontradas = Inscricao.objects.filter(
            codigo_eol__in=codigos,
            edicao__status=StatusEdicao.ATIVA,
            edicao__inscricoes_inicio__lte=hoje,
            edicao__data_fim__gte=hoje,
        )
        escolhidas: dict[str, Inscricao] = {}
        for inscricao in encontradas:
            atual = escolhidas.get(inscricao.codigo_eol)
            if atual is None or _prefere_inscricao(inscricao, atual):
                escolhidas[inscricao.codigo_eol] = inscricao
        return escolhidas

    def listar(self, **filtros: object) -> QuerySet[Inscricao]:
        """Lista inscrições aplicando os filtros da tela de listagem."""
        consulta = Inscricao.objects.select_related("polo", "edicao")
        mapa_exato = {
            "tipo_estudante": "tipo_estudante",
            "grupo": "grupo",
            "status": "status",
            "polo": "polo__uuid",
        }
        for parametro, campo in mapa_exato.items():
            valor = filtros.get(parametro)
            if valor:
                consulta = consulta.filter(**{campo: valor})
        if filtros.get("codigo_eol"):
            valor = str(filtros["codigo_eol"]).strip()
            consulta = consulta.filter(codigo_eol__icontains=valor)
        if filtros.get("cpf"):
            valor = str(filtros["cpf"]).strip()
            consulta = consulta.filter(cpf__icontains=valor)
        if filtros.get("cpf_participante"):
            valor = str(filtros["cpf_participante"]).strip()
            consulta = consulta.filter(cpf_participante__icontains=valor)
        if filtros.get("nome_participante"):
            consulta = consulta.filter(
                nome_participante__icontains=str(
                    filtros["nome_participante"]
                ).strip()
            )
        return consulta

    def existe_inscricao_por_cpf_participante(self, cpf: str | None) -> bool:
        """Verifica inscrição do CPF do participante na edição vigente."""
        digitos = "".join(c for c in (cpf or "") if c.isdigit())
        if len(digitos) != 11:
            raise ValidationError({"cpf": "Informe um CPF válido."})
        formatado = formatar_cpf(digitos)
        hoje = timezone.localdate()
        return Inscricao.objects.filter(
            cpf_participante__in=(digitos, formatado),
            edicao__status=StatusEdicao.ATIVA,
            edicao__inscricoes_inicio__lte=hoje,
            edicao__data_fim__gte=hoje,
        ).exists()

    def existe_inscricao_por_codigo_eol(
        self,
        codigo_eol: str | None,
        inscricao_uuid: str | None = None,
    ) -> bool:
        """Verifica o código EOL na edição vigente."""
        valor = (codigo_eol or "").strip()
        if not valor:
            raise ValidationError(
                {"codigo_eol": "Informe um código EOL válido."}
            )
        hoje = timezone.localdate()
        consulta = Inscricao.objects.filter(
            codigo_eol=valor,
            edicao__status=StatusEdicao.ATIVA,
            edicao__inscricoes_inicio__lte=hoje,
            edicao__data_fim__gte=hoje,
        )
        if inscricao_uuid:
            consulta = consulta.exclude(uuid=inscricao_uuid)
        return consulta.exists()

    def obter(self, uuid: object) -> Inscricao:
        """Obtém uma inscrição pelo UUID público."""
        return Inscricao.objects.select_related("polo", "edicao").get(
            uuid=uuid
        )

    @staticmethod
    def _agendar_email_confirmacao(inscricao: Inscricao) -> None:
        """Envia a confirmação após a gravação da inscrição completa."""
        if inscricao.status != StatusInscricao.COMPLETA:
            return

        edicao, polo = inscricao.edicao, inscricao.polo
        if edicao is None or polo is None:
            return

        destinatario = inscricao.email
        contexto = {
            "nome_responsavel": inscricao.responsavel_nome,
            "nome_participante": inscricao.nome_participante,
            "nome_edicao": edicao.nome,
            "data_inicio": edicao.data_inicio,
            "data_fim": edicao.data_fim,
            "nome_polo": polo.nome_polo,
        }

        def enviar_confirmacao() -> None:
            EnviaEmailService.enviar(
                destinatario=destinatario,
                assunto="Inscrição Recreio nas Férias",
                template_html="emails/inscricao_confirmada.html",
                contexto=contexto,
            )

        transaction.on_commit(enviar_confirmacao, robust=True)

    @transaction.atomic
    def criar(self, usuario: Any = None, **dados: Any) -> Inscricao:
        """Cria inscrição vinculada à edição com inscrições abertas e registra histórico."""
        dados.pop("status", None)
        dados.pop("edicao", None)
        edicao = EdicaoService.obter_vigente_para_inscricoes()
        if edicao is None:
            raise ValidationError(
                {"edicao": "Não há edição com inscrições abertas."}
            )
        dados["edicao"] = edicao

        inscricao_obj = Inscricao(**dados)
        snapshot = self._extrair_snapshot_participante(inscricao_obj)

        with contexto_auditoria(
            usuario=usuario,
            tipo_operacao=TipoOperacaoAuditoria.INCLUSAO,
            metadados_alvo=snapshot,
        ):
            inscricao_obj.save()

        self._agendar_email_confirmacao(inscricao_obj)
        return inscricao_obj

    @transaction.atomic
    def atualizar(
        self,
        inscricao: Inscricao,
        usuario: Any = None,
        **dados: Any,
    ) -> Inscricao:
        """Atualiza uma inscrição, recalcula status se não cancelada e registra histórico."""
        dados.pop("uuid", None)
        dados.pop("status", None)
        dados.pop("ativo", None)
        dados.pop("edicao", None)
        inscricao.refresh_from_db(
            from_queryset=Inscricao.objects.select_for_update()
        )

        for campo, valor in dados.items():
            setattr(inscricao, campo, valor)

        # Uma inscrição que já foi concluída pode voltar a rascunho.
        primeira_conclusao = (
            inscricao.status == StatusInscricao.RASCUNHO
            and inscricao.pode_ser_completa
            and not LogEntry.objects.get_for_object(inscricao)
            .filter(changes__status__1=StatusInscricao.COMPLETA)
            .exists()
        )

        with contexto_auditoria(
            usuario=usuario,
            tipo_operacao=TipoOperacaoAuditoria.ALTERACAO,
            metadados_alvo=self._extrair_snapshot_participante(inscricao),
        ):
            inscricao.save()

        if primeira_conclusao:
            self._agendar_email_confirmacao(inscricao)
        return inscricao

    @transaction.atomic
    def cancelar(self, inscricao: Inscricao, usuario: Any = None) -> Inscricao:
        """Cancela manualmente a inscrição e registra operação de cancelamento."""
        inscricao.refresh_from_db()
        inscricao.status = StatusInscricao.CANCELADA

        with contexto_auditoria(
            usuario=usuario,
            tipo_operacao=TipoOperacaoAuditoria.CANCELAMENTO,
            metadados_alvo=self._extrair_snapshot_participante(inscricao),
        ):
            inscricao.save(update_fields=("status", "atualizado_em"))

        return inscricao

    @transaction.atomic
    def reativar(self, inscricao: Inscricao, usuario: Any = None) -> Inscricao:
        """Reativa, recalcula o status no save() e registra operação de reativação."""
        inscricao.refresh_from_db()
        inscricao.status = StatusInscricao.RASCUNHO

        with contexto_auditoria(
            usuario=usuario,
            tipo_operacao=TipoOperacaoAuditoria.REATIVACAO,
            metadados_alvo=self._extrair_snapshot_participante(inscricao),
        ):
            inscricao.save()

        return inscricao

    @transaction.atomic
    def excluir(self, inscricao: Inscricao, usuario: Any = None) -> None:
        """Remove a inscrição e registra operação de exclusão."""
        inscricao.refresh_from_db()
        snapshot = self._extrair_snapshot_participante(inscricao)

        with contexto_auditoria(
            usuario=usuario,
            tipo_operacao=TipoOperacaoAuditoria.EXCLUSAO,
            metadados_alvo=snapshot,
        ):
            inscricao.delete()

    def listar_polos_elegiveis(
        self, dre_codigo_eol: str | None = None
    ) -> QuerySet[Polo]:
        """Lista polos ativos oficiais da edição com inscrições abertas."""
        hoje = timezone.localdate()
        consulta = Polo.objects.filter(
            status=StatusPolo.ATIVO,
            definicoes__tipo=TipoPolo.OFICIAL,
            definicoes__edicao__inscricoes_inicio__lte=hoje,
            definicoes__edicao__inscricoes_fim__gte=hoje,
        ).distinct()
        if dre_codigo_eol and dre_codigo_eol.strip():
            consulta = consulta.filter(dre_codigo_eol=dre_codigo_eol.strip())
        return consulta.order_by("nome_polo")

    def listar_polos_oficiais(self) -> QuerySet[Polo]:
        """Lista polos que foram oficiais ao menos uma vez."""
        return (
            Polo.objects.filter(definicoes__tipo=TipoPolo.OFICIAL)
            .distinct()
            .order_by("nome_polo")
        )

    def listar_historico(self, inscricao: Inscricao) -> list[dict[str, Any]]:
        """Lista o histórico consolidado de alterações de uma inscrição existente."""
        return HistoricoAlteracoesService.listar_por_objeto(
            instancia=inscricao,
            campos_ignorados=self.CAMPOS_IGNORADOS_HISTORICO_INSCRICAO,
            labels_customizados=self.LABELS_HISTORICO_INSCRICAO,
            metadados_alvo_fallback=self._extrair_snapshot_participante(inscricao),
        )

    def listar_historico_por_uuid(self, inscricao_uuid: Any) -> list[dict[str, Any]]:
        """
        Lista o histórico da inscrição pelo UUID mesmo se ela tiver sido excluída fisicamente.
        Levanta ValidationError se não existir inscrição nem histórico para o UUID informado.
        """
        try:
            uuid_normalizado = str(UUID(str(inscricao_uuid)))
        except (ValueError, TypeError) as exc:
            raise ValidationError({"uuid": "Inscrição não encontrada."}) from exc

        inscricao_existente = (
            Inscricao.objects.select_related("polo", "edicao")
            .filter(uuid=uuid_normalizado)
            .first()
        )
        if inscricao_existente is not None:
            return self.listar_historico(inscricao_existente)

        content_type = ContentType.objects.get_for_model(Inscricao)
        entries = (
            LogEntry.objects.filter(content_type=content_type)
            .filter(
                Q(additional_data__alvo__inscricao_uuid=uuid_normalizado)
                | Q(serialized_data__icontains=uuid_normalizado)
                | Q(changes__icontains=uuid_normalizado)
            )
            .select_related("actor")
            .order_by("-timestamp", "-id")
        )

        if not entries.exists():
            raise ValidationError({"uuid": "Inscrição não encontrada."})

        return HistoricoAlteracoesService.formatar_entries(
            entries=entries,
            model_cls=Inscricao,
            campos_ignorados=self.CAMPOS_IGNORADOS_HISTORICO_INSCRICAO,
            labels_customizados=self.LABELS_HISTORICO_INSCRICAO,
            metadados_alvo_fallback={"inscricao_uuid": uuid_normalizado},
        )
