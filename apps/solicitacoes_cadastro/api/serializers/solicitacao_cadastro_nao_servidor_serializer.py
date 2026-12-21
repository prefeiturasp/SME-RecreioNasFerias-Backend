"""Contratos HTTP das solicitações de cadastro."""

from collections.abc import Mapping

from django.core.exceptions import ValidationError
from rest_framework import serializers

from apps.core.utils.cpf import normalizar_cpf, validar_cpf
from apps.solicitacoes_cadastro.constants import PERFIS_NAO_SERVIDOR
from apps.solicitacoes_cadastro.models import SolicitacaoCadastroNaoServidor


class SolicitacaoCadastroNaoServidorCreateSerializer(serializers.Serializer):
    """Valida o formulário público de solicitação de acesso."""

    nome_completo = serializers.CharField(max_length=255, trim_whitespace=True)
    cpf = serializers.CharField(max_length=14, trim_whitespace=True)
    email = serializers.EmailField(max_length=254)
    dre_codigo = serializers.CharField(max_length=50, trim_whitespace=True)
    unidade_codigo = serializers.CharField(max_length=50, trim_whitespace=True)
    perfil_requerido = serializers.ChoiceField(choices=PERFIS_NAO_SERVIDOR)

    def validate_cpf(self, value: str) -> str:
        """Normaliza e valida o CPF antes de chegar ao service."""
        try:
            validar_cpf(value)
        except ValidationError as exc:
            raise serializers.ValidationError(
                "Informe um CPF válido."
            ) from exc
        return normalizar_cpf(value)


class SolicitacaoCadastroNaoServidorSerializer(serializers.ModelSerializer):
    """Expõe a solicitação sem permitir alterar status ou timestamps."""

    class Meta:
        """Define os campos da fila administrativa."""

        model = SolicitacaoCadastroNaoServidor
        fields = (
            "uuid",
            "nome_completo",
            "cpf",
            "email",
            "dre_codigo",
            "dre_nome",
            "unidade_codigo",
            "unidade_nome",
            "perfil_requerido",
            "eh_servidor",
            "status",
            "criado_em",
        )
        read_only_fields = fields


class SolicitacaoCadastroNaoServidorUpdateSerializer(serializers.Serializer):
    """Aceita somente a alteração do perfil de acesso requerido."""

    perfil_requerido = serializers.ChoiceField(choices=PERFIS_NAO_SERVIDOR)

    def validate(self, attrs):
        """Exige o perfil mesmo quando a atualização for parcial."""
        if "perfil_requerido" not in attrs:
            raise serializers.ValidationError(
                {"perfil_requerido": "Este campo é obrigatório."}
            )
        return attrs
