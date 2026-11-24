"""ViewSet HTTP de consulta e cadastro de servidores."""

from __future__ import annotations

from typing import Any

from django.db.models import QuerySet
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core.api.serializers.usuario_serializer import (
    ServidorConsultaSerializer,
    UsuarioCadastroSerializer,
    UsuarioFiltroSerializer,
    UsuarioListagemSerializer,
)
from apps.core.models import Usuario
from apps.core.permissions import PermissaoUsuario
from apps.core.services import UsuarioService
from apps.core.utils.paginacao_customizada import PaginacaoCustomizada
from apps.integracoes.eol.exceptions import (
    EolConfigError,
    EolError,
    ServidorNaoEncontradoError,
)


def _resposta_erro_eol(exc: EolError) -> Response:
    """Traduz falha da EOL para o status HTTP da história."""
    if isinstance(exc, ServidorNaoEncontradoError):
        codigo = status.HTTP_404_NOT_FOUND
    elif isinstance(exc, EolConfigError):
        codigo = status.HTTP_500_INTERNAL_SERVER_ERROR
    else:
        codigo = status.HTTP_502_BAD_GATEWAY
    return Response({"detalhe": str(exc)}, status=codigo)


@extend_schema_view(
    list=extend_schema(
        summary="Lista servidores",
        description="Lista os servidores cadastrados, com filtros combinados.",
        tags=["Usuários"],
        parameters=[
            OpenApiParameter(
                name="nome_completo",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Filtra o nome por trecho do texto.",
            ),
            OpenApiParameter(
                name="rf",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Filtra pelo registro funcional exato.",
            ),
            OpenApiParameter(
                name="cargo",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description="Filtra pelo código do cargo permitido.",
            ),
            OpenApiParameter(
                name="perfil_acesso",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Filtra pelo código do perfil de acesso.",
            ),
            OpenApiParameter(
                name="email",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Filtra o e-mail por trecho do texto.",
            ),
            OpenApiParameter(
                name="unidade_lotacao",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Filtra a unidade de lotação por trecho do texto.",
            ),
            OpenApiParameter(
                name="page_size",
                type=OpenApiTypes.INT,
                location=OpenApiParameter.QUERY,
                description="Quantidade de registros por página.",
            ),
            OpenApiParameter(
                name="desabilita_paginacao",
                type=OpenApiTypes.BOOL,
                location=OpenApiParameter.QUERY,
                description=(
                    "Se true, retorna todos os registros sem paginação."
                ),
            ),
        ],
    ),
)
class UsuarioViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    """Expõe a listagem, o cadastro e a consulta de servidores por RF."""

    queryset = Usuario.objects.none()
    serializer_class = UsuarioListagemSerializer
    permission_classes = [PermissaoUsuario]
    pagination_class = PaginacaoCustomizada
    service_class = UsuarioService

    def get_queryset(self) -> QuerySet[Usuario]:
        """Aplica os filtros validados na listagem de servidores."""
        if getattr(self, "action", None) != "list":
            return Usuario.objects.none()
        filtros = UsuarioFiltroSerializer(data=self.request.query_params)
        filtros.is_valid(raise_exception=True)
        dados = {
            campo: valor
            for campo, valor in filtros.validated_data.items()
            if valor not in ("", None)
        }
        return self.service_class().listar(**dados)

    @extend_schema(
        summary="Cadastra servidor",
        description=(
            "Localiza o servidor pelo RF na EOL e grava o cadastro "
            "no perfil informado."
        ),
        tags=["Usuários"],
        request=UsuarioCadastroSerializer,
        responses={
            201: UsuarioListagemSerializer,
            400: OpenApiResponse(
                description="Dados inválidos ou servidor já cadastrado."
            ),
            401: OpenApiResponse(description="Não autenticado."),
            403: OpenApiResponse(description="Sem permissão para cadastrar."),
            404: OpenApiResponse(description="Servidor não encontrado."),
            500: OpenApiResponse(description="Configuração da EOL inválida."),
            502: OpenApiResponse(
                description="Falha na consulta do servidor."
            ),
        },
    )
    def create(
        self,
        request: Request,
        *args: Any,
        **kwargs: Any,
    ) -> Response:
        """Cadastra o servidor localizado na EOL."""
        entrada = UsuarioCadastroSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        try:
            usuario = self.service_class().criar(**entrada.validated_data)
        except EolError as exc:
            return _resposta_erro_eol(exc)
        return Response(
            UsuarioListagemSerializer(usuario).data,
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        summary="Consulta servidor por RF",
        description=(
            "Recupera na EOL os dados cadastrais do servidor "
            "para preenchimento somente leitura."
        ),
        tags=["Usuários"],
        parameters=[
            OpenApiParameter(
                name="rf",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=True,
                description="Registro funcional do servidor.",
            ),
        ],
        responses={
            200: ServidorConsultaSerializer,
            400: OpenApiResponse(description="RF não informado."),
            401: OpenApiResponse(description="Não autenticado."),
            403: OpenApiResponse(description="Sem permissão para consultar."),
            404: OpenApiResponse(description="Servidor não encontrado."),
            500: OpenApiResponse(description="Configuração da EOL inválida."),
            502: OpenApiResponse(
                description="Falha na consulta do servidor."
            ),
        },
    )
    @action(
        detail=False,
        methods=["get"],
        url_path="consulta",
        url_name="consulta",
    )
    def consulta(self, request: Request) -> Response:
        """Devolve os dados do servidor localizado pelo RF."""
        try:
            servidor = self.service_class().consultar_por_rf(
                request.query_params.get("rf")
            )
        except EolError as exc:
            return _resposta_erro_eol(exc)
        return Response(ServidorConsultaSerializer(servidor).data)
