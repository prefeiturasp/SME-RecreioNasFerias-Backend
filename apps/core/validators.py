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
MENSAGEM_SERVIDOR_DUPLICADO = (
    "Erro: já existe servidor cadastrado com este RF."
)
MENSAGEM_PERFIL_INVALIDO = "Erro: tipo de perfil inválido."
MENSAGEM_PERFIL_INDISPONIVEL = (
    "Erro: o perfil informado não está disponível."
)


def validar_rf_informado(rf: str | None) -> str:
    """Exige o RF e devolve o valor sem espaços nas bordas."""
    codigo = (rf or "").strip()
    if not codigo:
        raise ValidationError({"rf": MENSAGEM_RF_OBRIGATORIO})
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
