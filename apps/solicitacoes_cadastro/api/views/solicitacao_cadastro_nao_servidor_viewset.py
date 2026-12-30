"""Endpoints de solicitação pública e consulta administrativa."""

import logging

from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)
from rest_framework import mixins, status, viewsets
from rest_framework.exceptions import Throttled
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import (
    ValidationError as DRFValidationError,
)
from rest_framework.throttling import ScopedRateThrottle

from apps.core.utils.paginacao_customizada import PaginacaoCustomizada
from apps.integracoes.eol.exceptions import EolError
from apps.solicitacoes_cadastro.api.exceptions import (
    FalhaIntegracaoSolicitacao,
    FalhaInternaSolicitacao,
)
from apps.solicitacoes_cadastro.api.serializers import (
    SolicitacaoCadastroNaoServidorCreateSerializer,
    SolicitacaoCadastroNaoServidorSerializer,
    SolicitacaoCadastroNaoServidorUpdateSerializer,
)
from apps.solicitacoes_cadastro.constants import (
    MENSAGEM_CPF_JA_EXISTE,
    MENSAGEM_FALHA_SOLICITACAO,
)
from apps.solicitacoes_cadastro.models import SolicitacaoCadastroNaoServidor
from apps.solicitacoes_cadastro.permissions import PermissaoGestaoSolicitacoes
from apps.solicitacoes_cadastro.services import SolicitacaoCadastroService

logger = logging.getLogger(__name__)


@extend_schema_view(
    list=extend_schema(
        summary="Lista solicitações de não servidores",
        tags=["Solicitações de cadastro"],
        parameters=[
            OpenApiParameter(
                name="nome",
                type=OpenApiTypes.STR,
                description="Filtra pelo nome completo do solicitante.",
                required=False,
            ),
            OpenApiParameter(
                name="status",
                type=OpenApiTypes.STR,
                description="Filtra pelo status da solicitação.",
                required=False,
            ),
            OpenApiParameter(
                name="dre_codigo",
                type=OpenApiTypes.STR,
                description="Filtra pelo código da DRE.",
                required=False,
            ),
            OpenApiParameter(
                name="unidade_codigo",
                type=OpenApiTypes.STR,
                description="Filtra pelo código EOL da unidade.",
                required=False,
            ),
            OpenApiParameter(
                name="data_solicitacao",
                type=OpenApiTypes.DATE,
                description=(
                    "Filtra pela data de criação no formato YYYY-MM-DD."
                ),
                required=False,
            ),
        ],
    ),
    create=extend_schema(
        summary="Solicita cadastro de não servidor",
        request=SolicitacaoCadastroNaoServidorCreateSerializer,
        responses={
            201: OpenApiResponse(description="Solicitação recebida."),
            400: OpenApiResponse(description="Dados inválidos ou CPF usado."),
            429: OpenApiResponse(description="Limite de envios excedido."),
            502: OpenApiResponse(description="Falha na consulta à EOL."),
        },
        tags=["Solicitações de cadastro"],
    ),
    retrieve=extend_schema(
        summary="Recupera solicitação de não servidor",
        responses=SolicitacaoCadastroNaoServidorSerializer,
        tags=["Solicitações de cadastro"],
    ),
    update=extend_schema(
        summary="Atualiza perfil requerido da solicitação",
        request=SolicitacaoCadastroNaoServidorUpdateSerializer,
        responses=SolicitacaoCadastroNaoServidorUpdateSerializer,
        tags=["Solicitações de cadastro"],
    ),
    partial_update=extend_schema(
        summary="Atualiza perfil requerido da solicitação",
        request=SolicitacaoCadastroNaoServidorUpdateSerializer,
        responses=SolicitacaoCadastroNaoServidorUpdateSerializer,
        tags=["Solicitações de cadastro"],
    ),
)
class SolicitacaoCadastroNaoServidorViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Expõe envio público e gestão permitida das solicitações."""

    queryset = SolicitacaoCadastroNaoServidor.objects.all()
    serializer_class = SolicitacaoCadastroNaoServidorSerializer
    permission_classes = [PermissaoGestaoSolicitacoes]
    pagination_class = PaginacaoCustomizada
    service_class = SolicitacaoCadastroService
    lookup_field = "uuid"

    def initialize_request(self, request, *args, **kwargs):
        """Define ação antes de selecionar autenticação e permissões."""
        self.action = self.action_map.get(request.method.lower())
        return super().initialize_request(request, *args, **kwargs)

    def get_permissions(self):
        """Deixa a criação acessível sem autenticação."""
        if self.action == "create":
            return []
        return super().get_permissions()

    def get_authenticators(self):
        """Não tenta autenticar o envio público do formulário."""
        if getattr(self, "action", None) == "create":
            return []
        return super().get_authenticators()

    def get_throttles(self):
        """Aplica rate limit apenas ao envio público."""
        if getattr(self, "action", None) == "create":
            return [ScopedRateThrottle()]
        return super().get_throttles()

    def throttled(self, request, wait):
        """Usa a mensagem pública padrão quando o limite é excedido."""
        raise Throttled(
            detail=MENSAGEM_FALHA_SOLICITACAO,
            wait=wait,
        )

    def get_queryset(self):
        """Obtém a fila pelo service do domínio."""
        if self.action == "list":
            return self.service_class.listar(
                nome=self.request.query_params.get("nome"),
                status=self.request.query_params.get("status"),
                dre_codigo=self.request.query_params.get("dre_codigo"),
                unidade_codigo=self.request.query_params.get(
                    "unidade_codigo"
                ),
                data_solicitacao=self.request.query_params.get(
                    "data_solicitacao"
                ),
            )
        return self.service_class.listar()

    def get_serializer_class(self):
        """Seleciona serializer de entrada, atualização ou leitura."""
        action = getattr(self, "action", None)
        if action == "create":
            return SolicitacaoCadastroNaoServidorCreateSerializer
        if action in {"update", "partial_update"}:
            return SolicitacaoCadastroNaoServidorUpdateSerializer
        return SolicitacaoCadastroNaoServidorSerializer

    throttle_scope = "solicitacao_nao_servidor"

    def create(self, request: Request, *args, **kwargs) -> Response:
        """Valida o contrato, delega o cadastro e confirma o recebimento."""
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            return Response(
                {
                    "detail": MENSAGEM_FALHA_SOLICITACAO,
                    "erros": serializer.errors,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        self.perform_create(serializer)
        return Response(
            {"detail": "Solicitação enviada com sucesso."},
            status=status.HTTP_201_CREATED,
        )

    def perform_create(
        self,
        serializer: SolicitacaoCadastroNaoServidorCreateSerializer,
    ) -> None:
        """Delega validação de domínio e persistência ao service."""
        try:
            serializer.instance = self.service_class().criar(
                **serializer.validated_data
            )
        except DjangoValidationError as exc:
            mensagem = (
                MENSAGEM_CPF_JA_EXISTE
                if MENSAGEM_CPF_JA_EXISTE in exc.messages
                else MENSAGEM_FALHA_SOLICITACAO
            )
            raise DRFValidationError(
                {"detail": mensagem}
            ) from exc
        except EolError as exc:
            raise FalhaIntegracaoSolicitacao() from exc
        except Exception as exc:
            logger.exception("Falha ao registrar solicitação de não servidor.")
            raise FalhaInternaSolicitacao() from exc

    def perform_update(
        self,
        serializer: SolicitacaoCadastroNaoServidorUpdateSerializer,
    ) -> None:
        """Delega a alteração permitida ao service do domínio."""
        serializer.instance = self.service_class().atualizar(
            serializer.instance,
            perfil_requerido=serializer.validated_data["perfil_requerido"],
        )
