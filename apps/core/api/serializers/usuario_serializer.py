"""Contratos HTTP de consulta de usuários."""

from rest_framework import serializers

from apps.core.models import CargoPermitido, Usuario
from apps.core.permission_catalog import PERFIS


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
            "cargo",
            "perfis",
        )
        read_only_fields = fields


class UsuarioFiltroSerializer(serializers.Serializer):
    """Valida os filtros aceitos pela consulta de usuários."""

    nome_completo = serializers.CharField(required=False)
    rf = serializers.CharField(required=False, max_length=32)
    cargo = serializers.CharField(required=False)
    perfil_acesso = serializers.CharField(required=False, max_length=150)
    email = serializers.CharField(required=False)
