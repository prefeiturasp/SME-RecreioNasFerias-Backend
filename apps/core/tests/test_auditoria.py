"""Testes da captura, formatação e consulta do histórico de auditoria."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch
from uuid import uuid4

import pytest
from auditlog.models import LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.api.serializers.historico_serializer import (
    CampoAlteradoSerializer,
    HistoricoOperacaoSerializer,
)
from apps.core.constants import TipoOperacaoAuditoria
from apps.core.services.auditoria_service import (
    HistoricoAlteracoesService,
    _adicionar_alvo_exclusao,
    _adicionar_displays_choices,
    _adicionar_displays_fk,
    _aplicar_contexto_auditoria,
    _contexto_atual,
    _definir_tipo_operacao,
    _obter_changes_dict,
    _obter_serialized_data_dict,
    _obter_valor_snapshot_inscricao,
    _resolver_alvo_exclusao_inscricao,
    _resolver_identificador_participante,
    contexto_auditoria,
    enriquecer_log_entry_com_contexto,
)
from apps.core.utils.auditoria_formatacao import (
    _converter_para_lista,
    _converter_texto_para_lista,
    _formatar_array_com_choices,
    _mapa_displays_fk,
    _obter_campo,
    _resolver_displays_choices_campo,
    _texto_fk_atual,
    extrair_dados_ator,
    normalizar_valor_campo,
    obter_label_campo,
    resolver_displays_choices,
    resolver_displays_fk,
)
from apps.inscricoes.api.serializers.inscricao_historico_serializer import (
    InscricaoHistoricoSerializer,
)
from apps.inscricoes.constants import Deficiencias, ProblemasSaude, StatusInscricao
from apps.inscricoes.models import Inscricao
from apps.inscricoes.services.inscricao_service import InscricaoService
from apps.polos.models import Polo

pytestmark = pytest.mark.django_db


def _criar_log_entry(
    *,
    changes=None,
    action=LogEntry.Action.UPDATE,
    additional_data=None,
    actor=None,
    model=Inscricao,
    object_pk="1",
):
    return LogEntry(
        action=action,
        changes=changes or {},
        additional_data=additional_data or {},
        actor=actor,
        content_type=ContentType.objects.get_for_model(model),
        object_pk=str(object_pk),
        timestamp=timezone.now(),
        object_repr="Objeto de teste",
    )


def test_contexto_auditoria_normaliza_tipo_e_limpa_contexto(usuario):
    assert _contexto_atual.get() is None
    with contexto_auditoria(
        usuario=usuario,
        tipo_operacao=TipoOperacaoAuditoria.ALTERACAO,
        metadados_alvo={"inscricao_uuid": "uuid-teste"},
    ) as contexto:
        assert contexto["tipo_operacao"] == "ALTERACAO"
        assert contexto["alvo"] == {"inscricao_uuid": "uuid-teste"}
        assert contexto["ator"]["usuario_id"] == usuario.pk
        assert _contexto_atual.get() is contexto
    assert _contexto_atual.get() is None


def test_contexto_auditoria_aceita_tipo_string_usuario_anonimo_e_excecao():
    class UsuarioAnonimo:
        is_authenticated = False

    def executar_contexto():
        with contexto_auditoria(
            usuario=UsuarioAnonimo(),
            tipo_operacao="OPERACAO_CUSTOM",
        ) as contexto:
            assert contexto["tipo_operacao"] == "OPERACAO_CUSTOM"
            assert contexto["ator"]["usuario_nome"] == "Sistema"
            raise RuntimeError("falha simulada")

    with pytest.raises(RuntimeError):
        executar_contexto()

    assert _contexto_atual.get() is None


def test_extrair_dados_ator_cobre_identificadores_e_nomes(usuario):
    assert extrair_dados_ator(None)["usuario_nome"] == "Sistema"

    usuario.rf = "RF123"
    dados_rf = extrair_dados_ator(usuario)
    assert dados_rf["usuario_identificador_tipo"] == "RF"
    assert dados_rf["usuario_identificador"] == "RF123"
    assert dados_rf["usuario_nome"] == usuario.nome_completo

    com_cpf = SimpleNamespace(
        is_authenticated=True,
        nome_completo="",
        cpf="12345678901",
        rf="",
        pk=12,
        username="",
        groups=SimpleNamespace(values_list=lambda *args, **kwargs: ["PERFIL"]),
        get_full_name=lambda: "Nome pelo método",
    )
    dados_cpf = extrair_dados_ator(com_cpf)
    assert dados_cpf["usuario_identificador_tipo"] == "CPF"
    assert dados_cpf["usuario_nome"] == "Nome pelo método"
    assert dados_cpf["perfis"] == ["PERFIL"]

    sem_grupo_ou_documento = SimpleNamespace(
        is_authenticated=True,
        nome_completo="",
        cpf="",
        rf=None,
        pk=33,
        username="",
        __str__=lambda self: "Ator textual",
    )
    dados_id = extrair_dados_ator(sem_grupo_ou_documento)
    assert dados_id["usuario_identificador_tipo"] == "ID"
    assert dados_id["usuario_identificador"] == "33"

    sem_nome_social = SimpleNamespace(
        is_authenticated=True,
        nome_completo="",
        cpf="",
        rf=None,
        pk=34,
        username="nome-login",
    )
    assert extrair_dados_ator(sem_nome_social)["usuario_nome"] == "nome-login"


def test_obter_label_campo_personalizado_verbose_e_fallback():
    assert obter_label_campo(Inscricao, "polo", {"polo": "Polo customizado"}) == (
        "Polo customizado"
    )
    assert obter_label_campo(Inscricao, "nome_participante") == "Nome do participante"
    assert obter_label_campo(Inscricao, "campo_que_nao_existe") == (
        "Campo que nao existe"
    )


def test_resolver_displays_fk_com_modelos_ausentes_e_valores_invalidos(
    polo_factory,
):
    polo = polo_factory(nome_polo="Polo Histórico")
    changes = {
        "polo": ["None", str(polo.pk)],
        "nome_participante": ["Antes", "Depois"],
        "campo_inexistente": ["1", "2"],
        "polo_invalido": ["1", "2"],
    }

    assert resolver_displays_fk(None, changes) == {}
    assert resolver_displays_fk(Inscricao, None) == {}
    displays = resolver_displays_fk(Inscricao, changes)
    assert displays == {"polo": {str(polo.pk): str(polo)}}
    assert _mapa_displays_fk(Inscricao, "polo", ["1"]) == {}
    assert _mapa_displays_fk(Inscricao, "nome_participante", ["1", "2"]) == {}
    assert _mapa_displays_fk(Inscricao, "polo", [None, ""]) == {}
    assert _mapa_displays_fk(Inscricao, "polo", ["nao-inteiro", "outro"]) == {}


def test_resolver_displays_choices_campo_simples_array_e_fallback():
    assert resolver_displays_choices(None, {"status": ["A", "B"]}) == {}
    assert resolver_displays_choices(Inscricao, {}) == {}
    assert _resolver_displays_choices_campo(
        model_cls=Inscricao,
        nome_campo="campo_inexistente",
        valores=["A", "B"],
    ) == {}
    assert _resolver_displays_choices_campo(
        model_cls=Inscricao,
        nome_campo="polo",
        valores=["1", "2"],
    ) == {}

    displays = resolver_displays_choices(
        Inscricao,
        {
            "status": ["RASCUNHO", "CANCELADA"],
            "deficiencias": [
                "['ALTAS_HABILIDADES', 'OUTRA']",
                "['OUTRA']",
            ],
            "campo_inexistente": ["A", "B"],
        },
    )
    assert displays["status"] == {
        "RASCUNHO": "Rascunho",
        "CANCELADA": "Cancelada",
    }
    assert displays["deficiencias"] == {
        "ALTAS_HABILIDADES": "Altas Habilidades / Superdotação",
        "OUTRA": "Outra",
    }
    assert resolver_displays_choices(
        Inscricao, {"status": [None, "", "VALOR_ANTIGO"]}
    ) == {}
    assert _resolver_displays_choices_campo(
        model_cls=Inscricao,
        nome_campo="status",
        valores=[None, ""],
    ) == {}


def test_formatar_e_converter_valores_de_array_choices():
    base_field = Inscricao._meta.get_field("deficiencias").base_field
    assert _converter_texto_para_lista("") == []
    assert _converter_texto_para_lista("None") == []
    assert _converter_texto_para_lista("[]") == []
    assert _converter_texto_para_lista("ALTAS_HABILIDADES") == [
        "ALTAS_HABILIDADES"
    ]
    assert _converter_texto_para_lista("['A', 'B']") == ["A", "B"]
    assert _converter_texto_para_lista("(1, 2)") == ["(1, 2)"]
    assert _converter_texto_para_lista("[(1, 2)]") == [(1, 2)]
    assert _converter_texto_para_lista("[inválido, 'OUTRA']") == [
        "inválido",
        "OUTRA",
    ]
    assert _converter_texto_para_lista("[123]") == [123]

    assert _converter_para_lista(None) == []
    assert _converter_para_lista(["A", "B"]) == ["A", "B"]
    assert _converter_para_lista(("A", "B")) == ["A", "B"]
    assert _converter_para_lista("['OUTRA']") == ["OUTRA"]
    assert _converter_para_lista(123) == [123]

    assert _formatar_array_com_choices(base_field, None) == ""
    assert _formatar_array_com_choices(
        base_field,
        [Deficiencias.ALTAS_HABILIDADES, Deficiencias.ALTAS_HABILIDADES, "", None],
    ) == "Altas Habilidades / Superdotação"
    assert _formatar_array_com_choices(
        base_field,
        ["OUTRA", "VALOR_ANTIGO"],
        {"OUTRA": "Rótulo congelado"},
    ) == "Rótulo congelado, VALOR_ANTIGO"


def test_normalizar_valores_de_campos_choices_fk_e_comuns(polo_factory):
    polo = polo_factory(nome_polo="Polo Atual")

    assert normalizar_valor_campo(
        model_cls=Inscricao,
        nome_campo="status",
        valor=StatusInscricao.RASCUNHO,
    ) == "Rascunho"
    assert normalizar_valor_campo(
        model_cls=Inscricao,
        nome_campo="status",
        valor="RASCUNHO",
        choice_displays={"status": {"RASCUNHO": "Rótulo histórico"}},
    ) == "Rótulo histórico"
    assert normalizar_valor_campo(
        model_cls=Inscricao,
        nome_campo="deficiencias",
        valor="['OUTRA']",
        choice_displays={"deficiencias": {"OUTRA": "Outra na época"}},
    ) == "Outra na época"
    assert normalizar_valor_campo(
        model_cls=Inscricao,
        nome_campo="problemas_saude",
        valor=[ProblemasSaude.ANEMIA, ProblemasSaude.OUTRO],
    ) == "Anemia, Outro"
    assert normalizar_valor_campo(
        model_cls=Inscricao,
        nome_campo="polo",
        valor=str(polo.pk),
        fk_displays={"polo": {str(polo.pk): "Nome histórico"}},
    ) == "Nome histórico"
    assert normalizar_valor_campo(
        model_cls=Inscricao,
        nome_campo="polo",
        valor=str(polo.pk),
    ) == str(polo)
    assert normalizar_valor_campo(
        model_cls=Inscricao,
        nome_campo="polo",
        valor="999999",
    ) == "999999"
    assert normalizar_valor_campo(
        model_cls=Inscricao,
        nome_campo="polo",
        valor="nao-inteiro",
    ) == "nao-inteiro"
    assert normalizar_valor_campo(
        model_cls=Inscricao,
        nome_campo="campo_inexistente",
        valor="valor livre",
    ) == "valor livre"
    for valor in (None, "None", ""):
        assert normalizar_valor_campo(
            model_cls=Inscricao,
            nome_campo="email",
            valor=valor,
        ) is None

    assert _obter_campo(Inscricao, "status") is Inscricao._meta.get_field("status")
    assert _obter_campo(Inscricao, "campo_inexistente") is None
    assert _texto_fk_atual(Inscricao._meta.get_field("polo"), "nao-inteiro") is None


def test_obter_changes_dict_e_serialized_data_em_formatos_suportados():
    entry = _criar_log_entry(changes={"status": ["A", "B"]})
    assert _obter_changes_dict(entry) == {"status": ["A", "B"]}
    entry.changes = {}
    assert _obter_changes_dict(entry) == {}

    with patch.object(
        LogEntry,
        "changes_dict",
        new_callable=PropertyMock,
        return_value='{"campo": ["A", "B"]}',
    ):
        assert _obter_changes_dict(entry) == {"campo": ["A", "B"]}
    with patch.object(
        LogEntry,
        "changes_dict",
        new_callable=PropertyMock,
        return_value="",
    ):
        assert _obter_changes_dict(entry) == {}

    entry.serialized_data = None
    assert _obter_serialized_data_dict(entry) == {}
    entry.serialized_data = {"uuid": "direto"}
    assert _obter_serialized_data_dict(entry) == {"uuid": "direto"}
    entry.serialized_data = json.dumps({"uuid": "json"})
    assert _obter_serialized_data_dict(entry) == {"uuid": "json"}
    entry.serialized_data = json.dumps(
        [{"pk": 7, "fields": {"uuid": "serializado"}}]
    )
    assert _obter_serialized_data_dict(entry) == {"pk": 7, "uuid": "serializado"}
    for serialized in ("{json inválido", json.dumps([]), json.dumps([{"pk": 2}]), "2"):
        entry.serialized_data = serialized
        assert _obter_serialized_data_dict(entry) == {}


def test_resolver_snapshot_exclusao_prioridades_e_fallback():
    dados = {"campo": "do serialized_data"}
    changes = {"campo": ["do diff", "novo"]}
    assert _obter_valor_snapshot_inscricao("campo", dados, changes) == (
        "do serialized_data"
    )
    assert _obter_valor_snapshot_inscricao("ausente", dados, changes) == ""
    assert _obter_valor_snapshot_inscricao(
        "campo", {}, {"campo": [None, "novo"]}
    ) == ""
    assert _obter_valor_snapshot_inscricao(
        "campo", {}, {"campo": ["None", "novo"]}
    ) == ""
    assert _obter_valor_snapshot_inscricao("campo", {}, {"campo": []}) == ""

    assert _resolver_identificador_participante(
        codigo_eol="EOL",
        cpf_participante="CPF-P",
        cpf_responsavel="CPF-R",
        inscricao_uuid="UUID",
    ) == ("EOL", "CODIGO_EOL")
    assert _resolver_identificador_participante(
        codigo_eol="",
        cpf_participante="CPF-P",
        cpf_responsavel="CPF-R",
        inscricao_uuid="UUID",
    ) == ("CPF-P", "CPF_PARTICIPANTE")
    assert _resolver_identificador_participante(
        codigo_eol="",
        cpf_participante="",
        cpf_responsavel="CPF-R",
        inscricao_uuid="UUID",
    ) == ("CPF-R", "CPF_RESPONSAVEL")
    assert _resolver_identificador_participante(
        codigo_eol="",
        cpf_participante="",
        cpf_responsavel="",
        inscricao_uuid="UUID",
    ) == ("UUID", "INSCRICAO_UUID")

    entry = _criar_log_entry()
    assert _resolver_alvo_exclusao_inscricao(entry, None) == {}
    assert _resolver_alvo_exclusao_inscricao(entry, Polo) == {}
    assert _resolver_alvo_exclusao_inscricao(entry, Inscricao) == {}
    entry.serialized_data = json.dumps(
        {
            "uuid": str(uuid4()),
            "nome_participante": "Participante",
            "codigo_eol": "EOL-1",
        }
    )
    alvo = _resolver_alvo_exclusao_inscricao(entry, Inscricao)
    assert alvo["participante_identificador"] == "EOL-1"
    assert alvo["participante_identificador_tipo"] == "CODIGO_EOL"

    entry.serialized_data = "{}"
    entry.changes = {
        "uuid": ["uuid-anterior", None],
        "nome_participante": ["Nome anterior", None],
        "cpf_participante": ["CPF participante", None],
    }
    alvo_diff = _resolver_alvo_exclusao_inscricao(entry, Inscricao)
    assert alvo_diff["inscricao_uuid"] == "uuid-anterior"
    assert alvo_diff["participante_identificador_tipo"] == "CPF_PARTICIPANTE"

    entry.changes = {"uuid": ["uuid-anterior", None], "cpf": ["CPF-R", None]}
    assert _resolver_alvo_exclusao_inscricao(entry, Inscricao)[
        "participante_identificador_tipo"
    ] == "CPF_RESPONSAVEL"


def test_aplicar_contexto_e_definir_tipo_operacao(usuario):
    entry = _criar_log_entry(actor=usuario)
    additional = {}
    contexto = {
        "operacao_uuid": "operacao-1",
        "tipo_operacao": "CANCELAMENTO",
        "ator": {"usuario_nome": "Snapshot"},
        "alvo": {"inscricao_uuid": "alvo-1"},
    }
    _aplicar_contexto_auditoria(additional, contexto, entry)
    assert additional == {
        "operacao_uuid": "operacao-1",
        "tipo_operacao": "CANCELAMENTO",
        "ator": {"usuario_nome": "Snapshot"},
        "alvo": {"inscricao_uuid": "alvo-1"},
    }

    sem_tipo_ou_alvo = {
        "operacao_uuid": "operacao-2",
        "tipo_operacao": None,
        "ator": {},
        "alvo": {},
    }
    additional = {"operacao_uuid": "existente"}
    _aplicar_contexto_auditoria(additional, sem_tipo_ou_alvo, entry)
    assert additional == {"operacao_uuid": "existente", "ator": {}}

    additional = {"ator": {"usuario_nome": "Pré-existente"}}
    _aplicar_contexto_auditoria(additional, None, entry)
    assert additional["ator"] == {"usuario_nome": "Pré-existente"}
    assert additional["operacao_uuid"]
    additional = {}
    _aplicar_contexto_auditoria(additional, None, entry)
    assert additional["ator"]["usuario_nome"] == usuario.nome_completo

    for action, expected in (
        (LogEntry.Action.CREATE, "INCLUSAO"),
        (LogEntry.Action.UPDATE, "ALTERACAO"),
        (LogEntry.Action.DELETE, "EXCLUSAO"),
        (999, "ALTERACAO"),
    ):
        data = {}
        _definir_tipo_operacao(data, action)
        assert data["tipo_operacao"] == expected
    data = {"tipo_operacao": "CUSTOM"}
    _definir_tipo_operacao(data, LogEntry.Action.CREATE)
    assert data["tipo_operacao"] == "CUSTOM"


def test_enriquecer_log_entry_sinal_com_e_sem_content_type(usuario, polo_factory):
    polo = polo_factory()
    entry_sem_content_type = _criar_log_entry(
        changes={"status": ["RASCUNHO", "COMPLETA"]},
        action=LogEntry.Action.UPDATE,
        model=Inscricao,
    )
    entry_sem_content_type.content_type_id = None
    enriquecer_log_entry_com_contexto(sender=LogEntry, instance=entry_sem_content_type)
    assert entry_sem_content_type.additional_data["tipo_operacao"] == "ALTERACAO"
    assert entry_sem_content_type.additional_data["ator"]["usuario_nome"] == "Sistema"

    entry = _criar_log_entry(
        changes={
            "polo": ["None", str(polo.pk)],
            "status": ["RASCUNHO", "CANCELADA"],
        },
        action=LogEntry.Action.UPDATE,
    )
    with contexto_auditoria(
        usuario=usuario,
        tipo_operacao=TipoOperacaoAuditoria.ALTERACAO,
        metadados_alvo={"inscricao_uuid": "uuid-contexto"},
    ):
        enriquecer_log_entry_com_contexto(sender=LogEntry, instance=entry)
    assert entry.additional_data["alvo"]["inscricao_uuid"] == "uuid-contexto"
    assert entry.additional_data["fk_displays"]["polo"][str(polo.pk)] == str(polo)
    assert entry.additional_data["choice_displays"]["status"]["CANCELADA"] == (
        "Cancelada"
    )

    entry_sem_modelo = _criar_log_entry(changes={}, model=Inscricao)
    entry_sem_modelo.content_type_id = None
    entry_sem_modelo.additional_data = {"ator": {"usuario_nome": "Mantido"}}
    enriquecer_log_entry_com_contexto(sender=LogEntry, instance=entry_sem_modelo)
    assert entry_sem_modelo.additional_data["ator"]["usuario_nome"] == "Mantido"
    assert "fk_displays" not in entry_sem_modelo.additional_data
    assert "choice_displays" not in entry_sem_modelo.additional_data


def test_helpers_adicionais_do_logentry_cobrem_guardas_e_merge(polo_factory):
    polo = polo_factory()
    entry = _criar_log_entry(
        changes={
            "polo": ["None", str(polo.pk)],
            "status": ["RASCUNHO", "CANCELADA"],
        },
        action=LogEntry.Action.DELETE,
    )

    additional = {"alvo": {"participante_nome": "Já presente"}}
    _adicionar_alvo_exclusao(additional, entry, Inscricao)
    assert additional["alvo"]["participante_nome"] == "Já presente"
    _adicionar_alvo_exclusao(
        {}, _criar_log_entry(action=LogEntry.Action.UPDATE), Inscricao
    )
    additional_sem_alvo = {"alvo": {"inscricao_uuid": "ja-tem"}}
    _adicionar_alvo_exclusao(additional_sem_alvo, entry, Inscricao)
    assert additional_sem_alvo["alvo"] == {"inscricao_uuid": "ja-tem"}

    entry_sem_snapshot = _criar_log_entry(
        action=LogEntry.Action.DELETE,
        changes={"uuid": ["uuid-anterior", None]},
    )
    additional = {"alvo": {"custom": "preservado"}}
    _adicionar_alvo_exclusao(additional, entry_sem_snapshot, Inscricao)
    assert additional["alvo"]["inscricao_uuid"] == "uuid-anterior"
    assert additional["alvo"]["custom"] == "preservado"

    additional = {"fk_displays": {"polo": {"antigo": "Nome anterior"}}}
    _adicionar_displays_fk(additional, entry, Inscricao)
    assert additional["fk_displays"]["polo"]["antigo"] == "Nome anterior"
    assert additional["fk_displays"]["polo"][str(polo.pk)] == str(polo)
    unchanged = {"fk_displays": {"existente": {"1": "Um"}}}
    _adicionar_displays_fk(unchanged, _criar_log_entry(changes={}), Inscricao)
    assert unchanged == {"fk_displays": {"existente": {"1": "Um"}}}

    additional = {"choice_displays": {"status": {"ANTIGO": "Rótulo antigo"}}}
    _adicionar_displays_choices(additional, entry, Inscricao)
    assert additional["choice_displays"]["status"]["ANTIGO"] == "Rótulo antigo"
    assert additional["choice_displays"]["status"]["CANCELADA"] == "Cancelada"
    unchanged = {"choice_displays": {"status": {"RASCUNHO": "Guardado"}}}
    _adicionar_displays_choices(unchanged, _criar_log_entry(changes={}), Inscricao)
    assert unchanged == {"choice_displays": {"status": {"RASCUNHO": "Guardado"}}}


def test_resolver_campos_ignorados_une_configuracoes(monkeypatch):
    monkeypatch.setattr(
        HistoricoAlteracoesService,
        "CAMPOS_IGNORADOS_POR_MODELO",
        {Inscricao: {"criado_em"}},
    )

    assert HistoricoAlteracoesService._resolver_campos_ignorados(
        Inscricao, {"atualizado_em"}
    ) == {"id", "criado_em", "atualizado_em"}
    assert HistoricoAlteracoesService._resolver_campos_ignorados(Inscricao) == {
        "id",
        "criado_em",
    }


def test_formatar_entries_criacao_alteracao_exclusao_e_fallbacks(usuario):
    inscricao = Inscricao(
        nome_participante="Participante de Teste",
        status=StatusInscricao.RASCUNHO,
    )
    create_entry = _criar_log_entry(
        changes={
            "nome_participante": [None, "Participante de Teste"],
            "status": [None, "RASCUNHO"],
            "criado_em": [None, "data"],
        },
        action=LogEntry.Action.CREATE,
        additional_data={
            "operacao_uuid": "operacao-create",
            "ator": {"usuario_nome": "Snapshot"},
            "alvo": {"inscricao_uuid": str(inscricao.uuid)},
            "choice_displays": {"status": {"RASCUNHO": "Rascunho antigo"}},
        },
        actor=usuario,
    )
    create_data = HistoricoAlteracoesService.formatar_entries(
        entries=[create_entry],
        model_cls=Inscricao,
        campos_ignorados={"criado_em"},
        labels_customizados={"nome_participante": "Participante"},
        metadados_alvo_fallback={"participante_nome": "Fallback"},
    )[0]
    create_fields = {item["campo"]: item for item in create_data["alteracoes"]}
    assert "criado_em" not in create_fields
    assert create_fields["nome_participante"]["campo_label"] == "Participante"
    assert create_fields["status"]["para"] == "Rascunho antigo"
    assert create_data["participante_nome"] == "Fallback"
    assert create_data["usuario_nome"] == "Snapshot"

    update_entry = _criar_log_entry(
        changes={"nome_participante": ["Antes", "Depois"], "id": ["1", "2"]},
        action=LogEntry.Action.UPDATE,
        additional_data={},
    )
    update_data = HistoricoAlteracoesService.formatar_entries(
        entries=[update_entry],
        model_cls=Inscricao,
    )[0]
    assert [item["campo"] for item in update_data["alteracoes"]] == [
        "nome_participante"
    ]
    assert update_data["tipo_operacao"] == TipoOperacaoAuditoria.ALTERACAO.value
    assert update_data["usuario_nome"] == "Sistema"

    delete_entry = _criar_log_entry(
        changes={"status": ["ATIVA", "None"]},
        action=LogEntry.Action.DELETE,
        additional_data={"tipo_operacao": "OPERACAO_CUSTOM"},
    )
    delete_data = HistoricoAlteracoesService.formatar_entries(
        entries=[delete_entry],
        model_cls=Inscricao,
    )[0]
    assert delete_data["tipo_operacao_label"] == "Operacao custom"
    assert delete_data["alteracoes"][0]["para"] is None
    assert HistoricoAlteracoesService.formatar_entries(
        entries=[], model_cls=Inscricao
    ) == []
    assert HistoricoAlteracoesService._inferir_tipo_operacao(
        LogEntry.Action.CREATE
    ) == "INCLUSAO"
    assert HistoricoAlteracoesService._inferir_tipo_operacao(
        LogEntry.Action.UPDATE
    ) == "ALTERACAO"
    assert HistoricoAlteracoesService._inferir_tipo_operacao(
        LogEntry.Action.DELETE
    ) == "EXCLUSAO"
    assert HistoricoAlteracoesService._inferir_tipo_operacao(999) == "ALTERACAO"
    assert HistoricoAlteracoesService._obter_label_tipo_operacao("CANCELAMENTO") == (
        "Cancelamento"
    )
    assert HistoricoAlteracoesService._obter_label_tipo_operacao("OPERACAO_CUSTOM") == (
        "Operacao custom"
    )


def test_consulta_historico_por_objeto_e_uuid_inscricao(
    inscricao_factory,
    usuario,
):
    inscricao = inscricao_factory(nome_participante="Histórico criado")
    service = InscricaoService()

    historico = service.listar_historico(inscricao)
    assert historico
    assert historico[0]["inscricao_uuid"] == str(inscricao.uuid)

    historico_uuid = service.listar_historico_por_uuid(str(inscricao.uuid))
    assert historico_uuid

    with pytest.raises(ValidationError):
        service.listar_historico_por_uuid("nao-e-uuid")
    with pytest.raises(ValidationError):
        service.listar_historico_por_uuid(str(uuid4()))

    service.excluir(inscricao, usuario=usuario)
    historico_excluido = service.listar_historico_por_uuid(str(inscricao.uuid))
    assert historico_excluido
    assert historico_excluido[0]["tipo_operacao"] == "EXCLUSAO"
    assert historico_excluido[0]["inscricao_uuid"] == str(inscricao.uuid)


def test_serializers_generico_e_de_inscricao():
    payload = {
        "id": 1,
        "operacao_uuid": str(uuid4()),
        "tipo_operacao": "INCLUSAO",
        "tipo_operacao_label": "Inclusão",
        "data": "2026-12-08",
        "hora": "10:00:00",
        "timestamp": "2026-12-08T10:00:00-03:00",
        "usuario_nome": "Gestor",
        "usuario_identificador_tipo": "RF",
        "usuario_identificador": "RF1234567",
        "perfis": ["ADMINISTRADOR_COCEU"],
        "inscricao_uuid": str(uuid4()),
        "alteracoes": [
            {
                "campo": "status",
                "campo_label": "Status",
                "de": None,
                "para": "Rascunho",
            }
        ],
    }
    campo_serializer = CampoAlteradoSerializer(data=payload["alteracoes"][0])
    assert campo_serializer.is_valid(), campo_serializer.errors
    serializer = HistoricoOperacaoSerializer(data=payload)
    assert serializer.is_valid(), serializer.errors
    inscricao_serializer = InscricaoHistoricoSerializer(data=payload)
    assert inscricao_serializer.is_valid(), inscricao_serializer.errors
    assert inscricao_serializer.validated_data["participante_nome"] is None

