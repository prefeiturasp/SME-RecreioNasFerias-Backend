from __future__ import annotations

import ast
from typing import Any

from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import models


def extrair_dados_ator(usuario: Any) -> dict[str, Any]:
    """Captura o snapshot do usuário responsável no momento da ação."""
    if not usuario or not getattr(usuario, "is_authenticated", False):
        return {
            "usuario_id": None,
            "usuario_nome": "Sistema",
            "usuario_identificador_tipo": None,
            "usuario_identificador": None,
            "perfis": [],
        }

    nome = (
        getattr(usuario, "nome_completo", None)
        or (usuario.get_full_name() if hasattr(usuario, "get_full_name") else "")
        or getattr(usuario, "username", "")
        or str(usuario)
    )

    rf = getattr(usuario, "rf", None)
    cpf = getattr(usuario, "cpf", None)

    if rf:
        usuario_identificador_tipo = "RF"
        usuario_identificador = str(rf)
    elif cpf:
        usuario_identificador_tipo = "CPF"
        usuario_identificador = str(cpf)
    else:
        usuario_identificador_tipo = "ID"
        usuario_identificador = str(usuario.pk)

    perfis = (
        list(usuario.groups.values_list("name", flat=True))
        if hasattr(usuario, "groups")
        else []
    )

    return {
        "usuario_id": usuario.pk,
        "usuario_nome": nome,
        "usuario_identificador_tipo": usuario_identificador_tipo,
        "usuario_identificador": usuario_identificador,
        "perfis": perfis,
    }


def obter_label_campo(
    model_cls: type[models.Model],
    nome_campo: str,
    labels_customizados: dict[str, str] | None = None,
) -> str:
    """Resolve o rótulo legível do campo na leitura (customizado -> verbose_name -> fallback)."""
    if labels_customizados and nome_campo in labels_customizados:
        return labels_customizados[nome_campo]

    try:
        field = model_cls._meta.get_field(nome_campo)
        verbose = getattr(field, "verbose_name", None)
        if verbose:
            texto = str(verbose)
            return texto[0].upper() + texto[1:] if texto else nome_campo
    except FieldDoesNotExist:
        pass

    return nome_campo.replace("_", " ").capitalize()


def resolver_displays_fk(
    model_cls: type[models.Model] | None,
    changes: dict[str, Any] | None,
) -> dict[str, dict[str, str]]:
    """
    Resolve no momento da gravação o texto legível (str(obj)) de campos ForeignKey
    presentes no diff do auditlog para preservar o nome da época em additional_data.
    """
    if not model_cls or not changes:
        return {}

    displays_por_campo: dict[str, dict[str, str]] = {}

    for nome_campo, valores in changes.items():
        mapa_pk_texto = _mapa_displays_fk(model_cls, nome_campo, valores)
        if mapa_pk_texto:
            displays_por_campo[nome_campo] = mapa_pk_texto

    return displays_por_campo


def resolver_displays_choices(
    model_cls: type[models.Model] | None,
    changes: dict[str, Any] | None,
) -> dict[str, dict[str, str]]:
    """Captura os labels de choices dos valores presentes no diff do auditlog."""
    if not model_cls or not changes:
        return {}

    displays_por_campo: dict[str, dict[str, str]] = {}
    for nome_campo, valores in changes.items():
        mapa_campo = _resolver_displays_choices_campo(
            model_cls=model_cls,
            nome_campo=nome_campo,
            valores=valores,
        )
        if mapa_campo:
            displays_por_campo[nome_campo] = mapa_campo

    return displays_por_campo


def _resolver_displays_choices_campo(
    *,
    model_cls: type[models.Model],
    nome_campo: str,
    valores: Any,
) -> dict[str, str]:
    field = _obter_campo(model_cls, nome_campo)
    if field is None:
        return {}

    base_field = getattr(field, "base_field", None)
    campo_choices = base_field or field
    choices = getattr(campo_choices, "flatchoices", None)
    if not choices:
        return {}

    mapa_choices = {str(chave): str(label) for chave, label in choices}
    valores_diff = valores if isinstance(valores, (list, tuple)) else (valores,)
    return _mapear_labels_choices(
        valores_diff=valores_diff,
        mapa_choices=mapa_choices,
        campo_array=base_field is not None,
    )


def _mapear_labels_choices(
    *,
    valores_diff: Any,
    mapa_choices: dict[str, str],
    campo_array: bool,
) -> dict[str, str]:
    mapa_campo: dict[str, str] = {}

    for valor_diff in valores_diff:
        valores_campo = (
            _converter_para_lista(valor_diff) if campo_array else [valor_diff]
        )
        for valor in valores_campo:
            if valor is None or str(valor) in {"", "None"}:
                continue

            chave = str(valor).strip()
            label = mapa_choices.get(chave)
            if label is not None:
                mapa_campo[chave] = label

    return mapa_campo


def _mapa_displays_fk(
    model_cls: type[models.Model], nome_campo: str, valores: Any
) -> dict[str, str]:
    """Mapeia pk -> str(obj) para os valores do diff de um campo ForeignKey."""
    if not isinstance(valores, (list, tuple)) or len(valores) != 2:
        return {}

    field = _obter_campo(model_cls, nome_campo)
    if not isinstance(field, models.ForeignKey) or field.related_model is None:
        return {}

    pks_candidatos = [
        str(raw_val)
        for raw_val in valores
        if raw_val is not None and raw_val != "None" and str(raw_val).strip() != ""
    ]
    if not pks_candidatos:
        return {}

    try:
        relacionados = field.related_model._default_manager.filter(pk__in=pks_candidatos)
        return {str(obj.pk): str(obj) for obj in relacionados}
    except (ValueError, ValidationError):
        return {}


def _converter_texto_para_lista(texto: str) -> list[Any]:
    """Converte string (possivelmente no formato de lista) em lista Python."""
    if not texto or texto in {"None", "[]"}:
        return []
    if not (texto.startswith("[") and texto.endswith("]")):
        return [texto]

    try:
        parsed = ast.literal_eval(texto)
        if isinstance(parsed, (list, tuple)):
            return list(parsed)
    except (ValueError, SyntaxError):
        pass

    miolo = texto[1:-1].strip()
    return [parte.strip().strip("'\"") for parte in miolo.split(",") if parte.strip()]


def _converter_para_lista(valor: Any) -> list[Any]:
    """Converte list/tuple ou string representando lista em lista Python."""
    if valor is None:
        return []
    if isinstance(valor, (list, tuple)):
        return list(valor)
    if isinstance(valor, str):
        return _converter_texto_para_lista(valor.strip())
    return [valor]


def _formatar_array_com_choices(
    base_field: Any,
    valor: Any,
    displays_choices: dict[str, str] | None = None,
) -> str:
    """
    Formata ArrayField com base_field.choices traduzindo os itens para seus labels
    e unindo por ', '. Retorna '' quando vazio.
    """
    itens = _converter_para_lista(valor)
    if not itens:
        return ""

    mapa_choices = dict(getattr(base_field, "flatchoices", None) or getattr(base_field, "choices", []))
    labels: list[str] = []

    for item in itens:
        if item is None or str(item).strip() in {"", "None"}:
            continue
        chave = str(item).strip()
        label = (displays_choices or {}).get(chave)
        if label is None:
            label = mapa_choices.get(chave, mapa_choices.get(item, chave))
        texto_label = str(label).strip()
        if texto_label and texto_label not in labels:
            labels.append(texto_label)

    return ", ".join(labels)


def normalizar_valor_campo(
    *,
    model_cls: type[models.Model],
    nome_campo: str,
    valor: Any,
    fk_displays: dict[str, dict[str, str]] | None = None,
    choice_displays: dict[str, dict[str, str]] | None = None,
) -> Any:
    """
    Normaliza valores de campos na leitura:
    - ArrayField com choices: lista de labels separados por ', ' ou '' se vazio;
    - ForeignKey: texto congelado em fk_displays (com fallback para consulta atual);
    - Choices: label congelado em choice_displays, com fallback para o label atual;
    - Vazios ('None', '') em campos comuns: None.
    """
    field = _obter_campo(model_cls, nome_campo)
    base_field = getattr(field, "base_field", None)
    displays_campo = (choice_displays or {}).get(nome_campo, {})
    if base_field is not None and getattr(base_field, "choices", None):
        return _formatar_array_com_choices(base_field, valor, displays_campo)

    if valor is None or valor == "None" or valor == "":
        return None

    chave_valor = str(valor)

    texto_gravado = (fk_displays or {}).get(nome_campo, {}).get(chave_valor)
    if texto_gravado is not None:
        return texto_gravado

    if field is None:
        return valor

    label_gravado = displays_campo.get(chave_valor)
    if label_gravado is not None:
        return label_gravado

    if isinstance(field, models.ForeignKey) and field.related_model is not None:
        return _texto_fk_atual(field, valor) or chave_valor

    if getattr(field, "choices", None):
        mapa_choices = dict(field.flatchoices)
        if valor in mapa_choices:
            return str(mapa_choices[valor])

    return valor


def _obter_campo(model_cls: type[models.Model], nome_campo: str) -> Any:
    try:
        return model_cls._meta.get_field(nome_campo)
    except FieldDoesNotExist:
        return None


def _texto_fk_atual(field: Any, valor: Any) -> str | None:
    try:
        obj = field.related_model._default_manager.filter(pk=valor).first()
    except (ValueError, ValidationError):
        return None
    return str(obj) if obj is not None else None
