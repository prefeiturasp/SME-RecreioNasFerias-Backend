"""Contratos HTTP de consulta e cadastro de usuários."""

from __future__ import annotations

from rest_framework import serializers

from apps.core.models import CargoPermitido, Usuario
from apps.core.permission_catalog import PERFIS
from apps.core.services.usuario_service import ServidorConsultado
from apps.core.utils.cpf import anonimizar_cpf

TIPOS_PERFIL = [
    (str(perfil["codigo"]), str(perfil["nome"])) for perfil in PERFIS
]


class CargoPermitidoResumoSerializer(serializers.ModelSerializer):
    """Representa os dados essenciais do cargo associado ao usuário."""

    class Meta:
        """Configuração do contrato resumido de cargo permitido."""

        """Configuração do contrato resumido de cargo associado ao usuário."""
        model = CargoPermitido
        fields = ("uuid", "codigo_cargo", "descricao_cargo")
        read_only_fields = fields


class UsuarioListagemSerializer(serializers.ModelSerializer):
    """Representa os campos de usuário disponíveis na consulta."""

    cargo = CargoPermitidoResumoSerializer(
        source="cargo_permitido",
        read_only=True,
        allow_null=True,
    )
    perfis = serializers.SerializerMethodField()
    
    cpf_anonimizado = serializers.SerializerMethodField()

    @staticmethod
    def get_cpf_anonimizado(usuario: Usuario) -> str:
        """Retorna o CPF anonimizado do usuário."""
        return anonimizar_cpf(usuario.cpf)

    @staticmethod
    def get_perfis(usuario: Usuario) -> list[dict[str, str]]:
        """Retorna código e nome formatado dos perfis RBAC do usuário."""
        codigos_usuario = {grupo.name for grupo in usuario.groups.all()}
        return [
            {
                "codigo": str(perfil["codigo"]),
                "nome": str(perfil["nome"]),
            }
            for perfil in PERFIS
            if str(perfil["codigo"]) in codigos_usuario
        ]

    class Meta:
        """Configuração do contrato de listagem de usuários."""

        model = Usuario
        fields = (
            "uuid",
            "rf",
            "nome_completo",
            "email",
            "cpf",
            "unidade_lotacao",
            "cargo",
            "perfis",
            "cpf_anonimizado",
            "is_active",
        )
        read_only_fields = fields


class UsuarioCadastroSerializer(serializers.Serializer):
    """Recebe o RF e o código de perfil para cadastrar o servidor."""

    rf = serializers.CharField(max_length=32)
    tipo_perfil = serializers.ChoiceField(choices=TIPOS_PERFIL)


class UsuarioAtualizacaoSerializer(UsuarioListagemSerializer):
    """Permite alterar o perfil de acesso do servidor."""

    tipo_perfil = serializers.ChoiceField(
        choices=TIPOS_PERFIL, write_only=True
    )

    class Meta:
        """Mantém os dados cadastrais somente para leitura."""

        model = Usuario
        fields = (*UsuarioListagemSerializer.Meta.fields, "tipo_perfil")
        read_only_fields = UsuarioListagemSerializer.Meta.read_only_fields


class CargoConsultaSerializer(serializers.Serializer):
    """Cargo exibido a partir da consulta do servidor na EOL."""

    codigo_cargo = serializers.IntegerField(read_only=True)
    descricao_cargo = serializers.CharField(read_only=True, allow_blank=True)


class ServidorConsultaSerializer(serializers.Serializer):
    """Dados somente leitura do servidor localizado na EOL."""

    rf = serializers.CharField(read_only=True)
    nome_completo = serializers.CharField(read_only=True)
    unidade_lotacao = serializers.CharField(read_only=True, allow_blank=True)
    cargo = CargoConsultaSerializer(read_only=True, allow_null=True)
    email = serializers.CharField(read_only=True, allow_blank=True)
    cpf = serializers.CharField(read_only=True, allow_blank=True)

    def to_representation(
        self,
        instance: ServidorConsultado,
    ) -> dict[str, object]:
        """Agrupa o primeiro cargo da EOL no objeto ``cargo``."""
        cargo = None
        if instance.codigo_cargo is not None:
            cargo = {
                "codigo_cargo": instance.codigo_cargo,
                "descricao_cargo": instance.descricao_cargo or "",
            }
        return {
            "rf": instance.rf,
            "nome_completo": instance.nome_completo,
            "unidade_lotacao": instance.unidade_lotacao,
            "cargo": cargo,
            "email": instance.email,
            "cpf": instance.cpf,
        }
