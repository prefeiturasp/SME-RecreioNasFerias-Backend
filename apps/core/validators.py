"""Validações centralizadas do domínio de usuários."""

from __future__ import annotations

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db.models import Q

from apps.core.models import Usuario
from apps.core.permission_catalog import PERFIS

MENSAGEM_RF_OBRIGATORIO = (
    "Informe o Registro Funcional (RF) para realizar a consulta."
)
MENSAGEM_RF_INVALIDO = (
    "Erro: o Registro Funcional (RF) deve ter até 7 dígitos."
)
TAMANHO_MAXIMO_RF = 7
MENSAGEM_SERVIDOR_DUPLICADO = (
    "Erro: já existe servidor cadastrado com este RF."
)
MENSAGEM_PERFIL_INVALIDO = "Erro: tipo de perfil inválido."
MENSAGEM_PERFIL_INDISPONIVEL = "Erro: o perfil informado não está disponível."
MENSAGEM_CARGO_INVALIDO = "Erro: código de cargo inválido."


def validar_codigo_cargo_filtro(cargo: str | int | None) -> int | None:
    """Aceita o código numérico do cargo ou a ausência do filtro."""
    if isinstance(cargo, int):
        return cargo
    texto = (cargo or "").strip()
    if not texto:
        return None
    if not texto.isdigit():
        raise ValidationError({"cargo": MENSAGEM_CARGO_INVALIDO})
    return int(texto)


def validar_rf_informado(rf: str | None) -> str:
    """Exige um RF numérico de até 7 dígitos, sem espaços nas bordas."""
    codigo = (rf or "").strip()
    if not codigo:
        raise ValidationError({"rf": MENSAGEM_RF_OBRIGATORIO})
    if not codigo.isdigit() or len(codigo) > TAMANHO_MAXIMO_RF:
        raise ValidationError({"rf": MENSAGEM_RF_INVALIDO})
    return codigo


def validar_servidor_nao_cadastrado(rf: str) -> None:
    """Impede um segundo cadastro com o mesmo RF ou username."""
    cadastrado = Usuario.objects.filter(Q(rf=rf) | Q(username=rf)).exists()
    if cadastrado:
        raise ValidationError({"rf": MENSAGEM_SERVIDOR_DUPLICADO})


def validar_tipo_perfil(tipo_perfil: str | None) -> str:
    """Aceita somente um código publicado em ``/api/v1/perfis/``."""
    codigo = (tipo_perfil or "").strip()
    codigos = {str(perfil["codigo"]) for perfil in PERFIS}
    if codigo not in codigos:
        raise ValidationError({"tipo_perfil": MENSAGEM_PERFIL_INVALIDO})
    if not Group.objects.filter(name=codigo).exists():
        raise ValidationError({"tipo_perfil": MENSAGEM_PERFIL_INDISPONIVEL})
    return codigo
