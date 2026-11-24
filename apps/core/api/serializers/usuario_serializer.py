"""Contratos HTTP de consulta e cadastro de usuários."""

from __future__ import annotations

from rest_framework import serializers

from apps.core.models import CargoPermitido, Usuario
from apps.core.permission_catalog import PERFIS
from apps.core.services.usuario_service import ServidorConsultado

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
        )
        read_only_fields = fields


class UsuarioFiltroSerializer(serializers.Serializer):
    """Valida os filtros aceitos pela consulta de usuários."""

    nome_completo = serializers.CharField(required=False, allow_blank=True)
    rf = serializers.CharField(required=False, allow_blank=True, max_length=32)
    cargo = serializers.IntegerField(required=False)
    perfil_acesso = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=150,
    )
    email = serializers.CharField(required=False, allow_blank=True)
    unidade_lotacao = serializers.CharField(required=False, allow_blank=True)


class UsuarioCadastroSerializer(serializers.Serializer):
    """Recebe o RF e o código de perfil para cadastrar o servidor."""

    rf = serializers.CharField(max_length=32)
    tipo_perfil = serializers.ChoiceField(choices=TIPOS_PERFIL)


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
