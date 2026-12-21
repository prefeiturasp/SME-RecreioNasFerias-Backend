"""Contratos HTTP das solicitações de cadastro."""

from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework import serializers

from apps.core.utils.cpf import anonimizar_cpf, normalizar_cpf, validar_cpf
from apps.solicitacoes_cadastro.constants import (
    PerfilSolicitacao,
)
from apps.solicitacoes_cadastro.models import SolicitacaoCadastroNaoServidor


class SolicitacaoCadastroNaoServidorCreateSerializer(serializers.Serializer):
    """Valida o formulário público de solicitação de acesso."""

    nome_completo = serializers.CharField(max_length=255, trim_whitespace=True)
    cpf = serializers.CharField(max_length=14, trim_whitespace=True)
    email = serializers.EmailField(max_length=254)
    dre_codigo = serializers.CharField(max_length=50, trim_whitespace=True)
    unidade_codigo = serializers.CharField(max_length=50, trim_whitespace=True)
    perfil_requerido = serializers.ChoiceField(
        choices=PerfilSolicitacao.choices
    )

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

    status_label = serializers.CharField(
        source="get_status_display", read_only=True
    )
    perfil_requerido_label = serializers.CharField(
        source="get_perfil_requerido_display", read_only=True
    )
    sigla_tipo_escola = serializers.CharField(
        source="unidade_sigla_tipo_escola", read_only=True
    )
    cpf_anonimizado = serializers.SerializerMethodField()

    criado_em_label = serializers.SerializerMethodField()

    nome_unidade_com_sigla_tipo_escola = serializers.SerializerMethodField()

    def get_cpf_anonimizado(
        self, obj: SolicitacaoCadastroNaoServidor
    ) -> str | None:
        """Retorna o CPF anonimizado da solicitação."""
        return anonimizar_cpf(obj.cpf)

    def get_criado_em_label(self, obj: SolicitacaoCadastroNaoServidor) -> str:
        """Formata a data de criação no fuso local da aplicação."""
        data_local = timezone.localtime(obj.criado_em)
        return data_local.strftime("%d/%m/%Y")

    def get_nome_unidade_com_sigla_tipo_escola(
        self, obj: SolicitacaoCadastroNaoServidor
    ) -> str:
        """Retorna o nome da unidade com a sigla do tipo de escola."""
        sigla = obj.unidade_sigla_tipo_escola
        nome = obj.unidade_nome

        return f"{sigla} {nome}" if sigla else f"{nome}"

    class Meta:
        """Define os campos da fila administrativa."""

        model = SolicitacaoCadastroNaoServidor
        fields = (
            "uuid",
            "nome_completo",
            "cpf",
            "cpf_anonimizado",
            "email",
            "dre_codigo",
            "dre_nome",
            "unidade_codigo",
            "unidade_nome",
            "sigla_tipo_escola",
            "nome_unidade_com_sigla_tipo_escola",
            "perfil_requerido",
            "perfil_requerido_label",
            "eh_servidor",
            "status",
            "status_label",
            "criado_em",
            "criado_em_label",
        )
        read_only_fields = fields


class SolicitacaoCadastroNaoServidorUpdateSerializer(serializers.Serializer):
    """Aceita somente a alteração do perfil de acesso requerido."""

    perfil_requerido = serializers.ChoiceField(
        choices=PerfilSolicitacao.choices
    )

    def validate(self, attrs):
        """Exige o perfil mesmo quando a atualização for parcial."""
        if "perfil_requerido" not in attrs:
            raise serializers.ValidationError(
                {"perfil_requerido": "Este campo é obrigatório."}
            )
        return attrs
