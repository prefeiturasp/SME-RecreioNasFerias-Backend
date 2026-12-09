from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
import json
from typing import Any
from uuid import uuid4

from auditlog.context import set_actor
from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.utils import timezone

from apps.core.constants import TipoOperacaoAuditoria
from apps.core.utils.auditoria_formatacao import (
    extrair_dados_ator,
    normalizar_valor_campo,
    obter_label_campo,
    resolver_displays_choices,
    resolver_displays_fk,
)

_contexto_atual: ContextVar[dict[str, Any] | None] = ContextVar(
    "auditoria_contexto_atual",
    default=None,
)


@contextmanager
def contexto_auditoria(
    *,
    usuario: Any = None,
    tipo_operacao: str | TipoOperacaoAuditoria | None = None,
    metadados_alvo: dict[str, Any] | None = None,
):
    """Define o contexto da operação (1 registro consolidado por operação) para o LogEntry."""
    tipo_valor = (
        tipo_operacao.value
        if isinstance(tipo_operacao, TipoOperacaoAuditoria)
        else tipo_operacao
    )

    payload_contexto = {
        "operacao_uuid": str(uuid4()),
        "tipo_operacao": tipo_valor,
        "ator": extrair_dados_ator(usuario),
        "alvo": metadados_alvo or {},
    }

    token = _contexto_atual.set(payload_contexto)
    try:
        if usuario and getattr(usuario, "is_authenticated", False):
            with set_actor(usuario):
                yield payload_contexto
        else:
            yield payload_contexto
    finally:
        _contexto_atual.reset(token)


def _obter_changes_dict(instance: LogEntry) -> dict[str, Any]:
    changes = instance.changes_dict
    if isinstance(changes, str):
        return json.loads(changes) if changes else {}
    return changes or {}


def _obter_serialized_data_dict(instance: LogEntry) -> dict[str, Any]:
    raw_data = getattr(instance, "serialized_data", None)
    if not raw_data:
        return {}
    if isinstance(raw_data, dict):
        return raw_data
    if isinstance(raw_data, str):
        try:
            parsed = json.loads(raw_data)
            if isinstance(parsed, dict):
                return parsed
            if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                fields = parsed[0].get("fields")
                if isinstance(fields, dict):
                    return {
                        "pk": parsed[0].get("pk"),
                        **fields,
                    }
        except (ValueError, TypeError):
            return {}
    return {}


def _obter_valor_snapshot_inscricao(
    campo: str,
    dados: dict[str, Any],
    changes: dict[str, Any],
) -> str:
    valor_serializado = dados.get(campo)
    if valor_serializado is not None:
        return str(valor_serializado)

    valores_alteracao = changes.get(campo)
    if isinstance(valores_alteracao, (list, tuple)) and valores_alteracao:
        valor_anterior = valores_alteracao[0]
        if valor_anterior is not None and str(valor_anterior) != "None":
            return str(valor_anterior)

    return ""


def _resolver_identificador_participante(
    *,
    codigo_eol: str,
    cpf_participante: str,
    cpf_responsavel: str,
    inscricao_uuid: str,
) -> tuple[str, str]:
    if codigo_eol:
        return codigo_eol, "CODIGO_EOL"
    if cpf_participante:
        return cpf_participante, "CPF_PARTICIPANTE"
    if cpf_responsavel:
        return cpf_responsavel, "CPF_RESPONSAVEL"
    return inscricao_uuid, "INSCRICAO_UUID"


def _resolver_alvo_exclusao_inscricao(
    instance: LogEntry,
    model_cls: type[models.Model] | None,
) -> dict[str, Any]:
    """
    Quando uma inscrição é excluída fora do InscricaoService (ex.: Django Admin local),
    extrai o snapshot do participante a partir do serialized_data ou changes_dict do LogEntry.
    """
    if not model_cls or model_cls._meta.model_name != "inscricao":
        return {}

    dados = _obter_serialized_data_dict(instance)
    changes = _obter_changes_dict(instance)

    inscricao_uuid = _obter_valor_snapshot_inscricao("uuid", dados, changes)
    nome_participante = _obter_valor_snapshot_inscricao(
        "nome_participante", dados, changes
    )
    identificador, identificador_tipo = _resolver_identificador_participante(
        codigo_eol=_obter_valor_snapshot_inscricao("codigo_eol", dados, changes),
        cpf_participante=_obter_valor_snapshot_inscricao(
            "cpf_participante", dados, changes
        ),
        cpf_responsavel=_obter_valor_snapshot_inscricao("cpf", dados, changes),
        inscricao_uuid=inscricao_uuid,
    )

    if not any([inscricao_uuid, nome_participante, identificador]):
        return {}

    return {
        "inscricao_uuid": inscricao_uuid,
        "participante_nome": nome_participante,
        "participante_identificador": identificador,
        "participante_identificador_tipo": identificador_tipo,
    }


def _aplicar_contexto_auditoria(additional: dict, ctx: dict | None, instance: LogEntry) -> None:
    if ctx:
        additional.setdefault("operacao_uuid", ctx["operacao_uuid"])
        if ctx.get("tipo_operacao"):
            additional["tipo_operacao"] = ctx["tipo_operacao"]
        additional["ator"] = ctx["ator"]
        if ctx.get("alvo"):
            additional["alvo"] = ctx["alvo"]
    else:
        additional.setdefault("operacao_uuid", str(uuid4()))
        if "ator" not in additional:
            additional["ator"] = extrair_dados_ator(instance.actor)


def _definir_tipo_operacao(additional: dict, action: int) -> None:
    if "tipo_operacao" in additional:
        return

    mapa_action = {
        LogEntry.Action.CREATE: TipoOperacaoAuditoria.INCLUSAO.value,
        LogEntry.Action.UPDATE: TipoOperacaoAuditoria.ALTERACAO.value,
        LogEntry.Action.DELETE: TipoOperacaoAuditoria.EXCLUSAO.value,
    }
    additional["tipo_operacao"] = mapa_action.get(
        action,
        TipoOperacaoAuditoria.ALTERACAO.value,
    )


def _adicionar_alvo_exclusao(additional: dict, instance: LogEntry, model_cls) -> None:
    alvo_atual = dict(additional.get("alvo") or {})
    if instance.action != LogEntry.Action.DELETE or alvo_atual.get("inscricao_uuid"):
        return

    alvo_exclusao = _resolver_alvo_exclusao_inscricao(instance, model_cls)
    if alvo_exclusao:
        additional["alvo"] = {**alvo_exclusao, **alvo_atual}


def _adicionar_displays_fk(additional: dict, instance: LogEntry, model_cls) -> None:
    changes = _obter_changes_dict(instance)
    fk_displays = resolver_displays_fk(model_cls, changes)
    if not fk_displays:
        return

    existente = dict(additional.get("fk_displays") or {})
    for campo, mapa in fk_displays.items():
        existente[campo] = {**existente.get(campo, {}), **mapa}
    additional["fk_displays"] = existente


def _adicionar_displays_choices(
    additional: dict,
    instance: LogEntry,
    model_cls,
) -> None:
    changes = _obter_changes_dict(instance)
    displays_choices = resolver_displays_choices(model_cls, changes)
    if not displays_choices:
        return

    existente = dict(additional.get("choice_displays") or {})
    for campo, mapa in displays_choices.items():
        existente[campo] = {**existente.get(campo, {}), **mapa}
    additional["choice_displays"] = existente


@receiver(pre_save, sender=LogEntry)
def enriquecer_log_entry_com_contexto(sender, instance: LogEntry, **kwargs):
    """Injeta contexto e labels históricos em additional_data."""
    additional = dict(instance.additional_data or {})
    _aplicar_contexto_auditoria(additional, _contexto_atual.get(), instance)
    _definir_tipo_operacao(additional, instance.action)

    model_cls = (
        instance.content_type.model_class()
        if instance.content_type_id and instance.content_type
        else None
    )

    # Garante snapshot de alvo mesmo em exclusões feitas fora do service (ex.: Django Admin)
    # Hoje funciona apenas para exclusões de inscrições, mas pode ser expandido para outros modelos.
    _adicionar_alvo_exclusao(additional, instance, model_cls)
    _adicionar_displays_fk(additional, instance, model_cls)
    _adicionar_displays_choices(additional, instance, model_cls)
    instance.additional_data = additional


class HistoricoAlteracoesService:
    """Serviço genérico para consulta e formatação do histórico de um modelo."""

    CAMPOS_IGNORADOS_PADRAO: set[str] = {"id"}
    CAMPOS_IGNORADOS_POR_MODELO: dict[type[models.Model], set[str]] = {}

    @classmethod
    def _resolver_campos_ignorados(
        cls,
        model_cls: type[models.Model],
        campos_ignorados: set[str] | None = None,
    ) -> set[str]:
        ignorados_modelo = cls.CAMPOS_IGNORADOS_POR_MODELO.get(model_cls, set())
        return (
            cls.CAMPOS_IGNORADOS_PADRAO
            | ignorados_modelo
            | (campos_ignorados or set())
        )

    @classmethod
    def listar_por_objeto(
        cls,
        *,
        instancia: models.Model,
        campos_ignorados: set[str] | None = None,
        labels_customizados: dict[str, str] | None = None,
        metadados_alvo_fallback: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        content_type = ContentType.objects.get_for_model(instancia.__class__)
        logs = (
            LogEntry.objects.filter(
                content_type=content_type,
                object_pk=str(instancia.pk),
            )
            .select_related("actor")
            .order_by("-timestamp", "-id")
        )

        return cls.formatar_entries(
            entries=logs,
            model_cls=instancia.__class__,
            campos_ignorados=campos_ignorados,
            labels_customizados=labels_customizados,
            metadados_alvo_fallback=metadados_alvo_fallback,
        )

    @classmethod
    def formatar_entries(
        cls,
        *,
        entries: Any,
        model_cls: type[models.Model],
        campos_ignorados: set[str] | None = None,
        labels_customizados: dict[str, str] | None = None,
        metadados_alvo_fallback: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        ignorados = cls._resolver_campos_ignorados(model_cls, campos_ignorados)
        labels_map = labels_customizados or {}
        fallback_alvo = metadados_alvo_fallback or {}

        return [
            cls._formatar_entrada(
                entry=entry,
                model_cls=model_cls,
                campos_ignorados=ignorados,
                labels_customizados=labels_map,
                metadados_alvo_fallback=fallback_alvo,
            )
            for entry in entries
        ]

    @classmethod
    def _formatar_entrada(
        cls,
        *,
        entry: LogEntry,
        model_cls: type[models.Model],
        campos_ignorados: set[str],
        labels_customizados: dict[str, str],
        metadados_alvo_fallback: dict[str, Any],
    ) -> dict[str, Any]:
        additional = entry.additional_data or {}
        tipo_operacao = additional.get("tipo_operacao") or cls._inferir_tipo_operacao(
            entry.action
        )
        tipo_operacao_label = cls._obter_label_tipo_operacao(tipo_operacao)

        ts_local = timezone.localtime(entry.timestamp)
        ator = additional.get("ator") or extrair_dados_ator(entry.actor)
        alvo = {**metadados_alvo_fallback, **(additional.get("alvo") or {})}
        fk_displays = additional.get("fk_displays") or {}
        choice_displays = additional.get("choice_displays") or {}
        alteracoes = cls._extrair_alteracoes(
            entry=entry,
            model_cls=model_cls,
            campos_ignorados=campos_ignorados,
            labels_customizados=labels_customizados,
            fk_displays=fk_displays,
            choice_displays=choice_displays,
        )

        return {
            "id": entry.id,
            "operacao_uuid": additional.get("operacao_uuid"),
            "tipo_operacao": tipo_operacao,
            "tipo_operacao_label": tipo_operacao_label,
            "data": ts_local.strftime("%Y-%m-%d"),
            "hora": ts_local.strftime("%H:%M:%S"),
            "timestamp": ts_local.isoformat(),
            "usuario_nome": ator.get("usuario_nome"),
            "usuario_identificador_tipo": ator.get("usuario_identificador_tipo"),
            "usuario_identificador": ator.get("usuario_identificador"),
            "perfis": ator.get("perfis", []),
            **alvo,
            "alteracoes": alteracoes,
        }

    @classmethod
    def _extrair_alteracoes(
        cls,
        *,
        entry: LogEntry,
        model_cls: type[models.Model],
        campos_ignorados: set[str],
        labels_customizados: dict[str, str],
        fk_displays: dict[str, dict[str, str]],
        choice_displays: dict[str, dict[str, str]],
    ) -> list[dict[str, Any]]:
        changes = _obter_changes_dict(entry)
        alteracoes: list[dict[str, Any]] = []

        if entry.action == LogEntry.Action.CREATE:
            for field in model_cls._meta.fields:
                nome_campo = field.name
                if nome_campo in campos_ignorados:
                    continue

                raw_para = None
                if nome_campo in changes:
                    _, raw_para = changes[nome_campo]

                valor_para = normalizar_valor_campo(
                    model_cls=model_cls,
                    nome_campo=nome_campo,
                    valor=raw_para,
                    fk_displays=fk_displays,
                    choice_displays=choice_displays,
                )

                alteracoes.append(
                    {
                        "campo": nome_campo,
                        "campo_label": obter_label_campo(
                            model_cls, nome_campo, labels_customizados
                        ),
                        "de": None,
                        "para": valor_para,
                    }
                )
            return alteracoes

        for nome_campo, valores in changes.items():
            if nome_campo in campos_ignorados:
                continue

            raw_de, raw_para = valores
            alteracoes.append(
                {
                    "campo": nome_campo,
                    "campo_label": obter_label_campo(
                        model_cls, nome_campo, labels_customizados
                    ),
                    "de": normalizar_valor_campo(
                        model_cls=model_cls,
                        nome_campo=nome_campo,
                        valor=raw_de,
                        fk_displays=fk_displays,
                        choice_displays=choice_displays,
                    ),
                    "para": normalizar_valor_campo(
                        model_cls=model_cls,
                        nome_campo=nome_campo,
                        valor=raw_para,
                        fk_displays=fk_displays,
                        choice_displays=choice_displays,
                    ),
                }
            )

        return alteracoes

    @staticmethod
    def _inferir_tipo_operacao(action: int) -> str:
        mapa = {
            LogEntry.Action.CREATE: TipoOperacaoAuditoria.INCLUSAO.value,
            LogEntry.Action.UPDATE: TipoOperacaoAuditoria.ALTERACAO.value,
            LogEntry.Action.DELETE: TipoOperacaoAuditoria.EXCLUSAO.value,
        }
        return mapa.get(action, TipoOperacaoAuditoria.ALTERACAO.value)

    @staticmethod
    def _obter_label_tipo_operacao(tipo_operacao: str) -> str:
        try:
            return TipoOperacaoAuditoria(tipo_operacao).label
        except ValueError:
            return tipo_operacao.replace("_", " ").capitalize()
