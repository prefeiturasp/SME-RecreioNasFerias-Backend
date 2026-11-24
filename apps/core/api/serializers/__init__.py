"""Serializers HTTP do app `core`."""

from apps.core.api.serializers.auth_serializer import (
    CargoSerializer,
    LoginRequestSerializer,
    LoginResponseSerializer,
    MeResponseSerializer,
    RefreshResponseSerializer,
    TokenVerifyRequestSerializer,
)
from apps.core.api.serializers.perfil_serializer import (
    PerfilSerializer,
    PermissaoPerfilSerializer,
)
from apps.core.api.serializers.usuario_serializer import (
    CargoConsultaSerializer,
    CargoPermitidoResumoSerializer,
    ServidorConsultaSerializer,
    UsuarioCadastroSerializer,
    UsuarioFiltroSerializer,
    UsuarioListagemSerializer,
)

__all__ = [
    "CargoConsultaSerializer",
    "CargoSerializer",
    "CargoPermitidoResumoSerializer",
    "LoginRequestSerializer",
    "LoginResponseSerializer",
    "MeResponseSerializer",
    "PerfilSerializer",
    "PermissaoPerfilSerializer",
    "RefreshResponseSerializer",
    "ServidorConsultaSerializer",
    "TokenVerifyRequestSerializer",
    "UsuarioCadastroSerializer",
    "UsuarioFiltroSerializer",
    "UsuarioListagemSerializer",
]
