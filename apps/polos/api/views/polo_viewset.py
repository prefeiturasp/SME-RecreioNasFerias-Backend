"""ViewSet HTTP do domínio de polos."""

from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
)
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.utils.paginacao_customizada import PaginacaoCustomizada
from apps.integracoes.eol.exceptions import (
    EolConfigError,
    EolContratoError,
    EolIndisponivelError,
)
from apps.polos.api.serializers import (
    DadosUnidadeSerializer,
    DreSerializer,
    PoloSerializer,
    PopularUnidadesDiretasSerializer,
    TipoEscolaSerializer,
    UnidadeEolSerializer,
)
from apps.polos.models import Polo
from apps.polos.permissions import PermissaoPolo
from apps.polos.services.polo_service import PoloService


@extend_schema_view(
    list=extend_schema(
        summary="Lista polos",
        tags=["Polos"],
        parameters=[
            OpenApiParameter(
                name="dre_codigo_eol",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Filtra pelo código EOL da DRE.",
            ),
            OpenApiParameter(
                name="tipo_ue",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Filtra pela sigla do tipo de UE.",
            ),
            OpenApiParameter(
                name="busca",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description=(
                    "Busca o termo no nome do Polo ou no nome da OSC."
                ),
            ),
            OpenApiParameter(
                name="gestao",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Filtra pela gestão do polo.",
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
                description="Se true, retorna todos os registros sem paginação.",
            ),
        ],
    ),
    create=extend_schema(summary="Cria polo", tags=["Polos"]),
    retrieve=extend_schema(summary="Recupera polo", tags=["Polos"]),
    update=extend_schema(summary="Atualiza polo", tags=["Polos"]),
    partial_update=extend_schema(
        summary="Atualiza parcialmente polo", tags=["Polos"]
    ),
    destroy=extend_schema(summary="Exclui polo", tags=["Polos"]),
)
class PoloViewSet(viewsets.ModelViewSet):
    """Expõe os casos de uso HTTP dos polos."""

    queryset = Polo.objects.all()
    serializer_class = PoloSerializer
    permission_classes = [PermissaoPolo]
    lookup_field = "uuid"
    service_class = PoloService
    pagination_class = PaginacaoCustomizada

    def get_queryset(self):
        """Retorna os polos pelo serviço de domínio."""
        if self.action != "list":
            return self.service_class().listar()
        return self.service_class().listar(
            dre_codigo_eol=self.request.query_params.get("dre_codigo_eol"),
            tipo_ue=self.request.query_params.get("tipo_ue"),
            busca=self.request.query_params.get("busca"),
            gestao=self.request.query_params.get("gestao"),
        )
        
    @extend_schema(
        summary="Obtém dados da unidade por código EOL",
        description="Retorna os dados de uma unidade específica pela integração EOL.",
        tags=["Polos"],
        parameters=[
            OpenApiParameter(
                name="codigo_eol",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Código EOL da unidade.",
                required=True,
            ),
        ],
        responses={
            200: DadosUnidadeSerializer,
            500: OpenApiResponse(description="Erro de configuração da EOL."),
            502: OpenApiResponse(description="Falha na integração com a EOL."),
        },
    )
        
    @action(
        detail=False,
        methods=["get"],
        url_path="dados-da-unidade",
        url_name="dados-da-unidade",
    )    
    def obter_dados_da_unidade_pelo_codigo_eol(self, request) -> Response:
        """Retorna os dados de uma unidade específica pela integração EOL."""
        try:
            dados_unidade = self.service_class().obter_dados_unidade(
                codigo_eol=request.query_params.get("codigo_eol")
            )
        except EolConfigError as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except (EolIndisponivelError, EolContratoError) as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(DadosUnidadeSerializer(dados_unidade).data)


    @extend_schema(
        summary="Lista tipos de escola",
        description=("Lista os tipos de escola disponíveis na EOL."),
        tags=["Polos"],
        responses={
            200: TipoEscolaSerializer(many=True),
            502: OpenApiResponse(description="Falha na integração com a EOL."),
        },
    )
    @action(
        detail=False,
        methods=["get"],
        url_path="tipos-escola",
        url_name="tipos-escola",
    )
    def tipos_escola(self, request) -> Response:
        """Retorna os tipos de escola normalizados pela integração EOL."""
        try:
            tipos_escola = self.service_class().listar_tipos_escola()
        except EolConfigError as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except (EolIndisponivelError, EolContratoError) as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(TipoEscolaSerializer(tipos_escola, many=True).data)

    @extend_schema(
        summary="Lista DREs",
        description=(
            "Lista publicamente as Diretorias Regionais de Educação "
            "disponíveis na EOL, sem exigir autenticação."
        ),
        tags=["Polos"],
        responses={
            200: DreSerializer(many=True),
            500: OpenApiResponse(description="Erro de configuração da EOL."),
            502: OpenApiResponse(description="Falha na integração com a EOL."),
        },
    )
    @action(
        detail=False,
        methods=["get"],
        url_path="dres",
        url_name="dres",
        authentication_classes=[],
        permission_classes=[],
    )
    def dres(self, request) -> Response:
        """Retorna publicamente as DREs normalizadas pela integração EOL."""
        try:
            dres = self.service_class().listar_dres()
        except EolConfigError as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except (EolIndisponivelError, EolContratoError) as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(DreSerializer(dres, many=True).data)

    @extend_schema(
        summary="Lista unidades por DRE",
        description=(
            "Lista as unidades da DRE e consulta os dados detalhados de "
            "cada unidade no EOL. A rota é pública."
        ),
        tags=["Polos"],
        parameters=[
            OpenApiParameter(
                name="codigo_dre",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                description="Código EOL da DRE.",
                required=True,
            ),
        ],
        responses={
            200: UnidadeEolSerializer(many=True),
            400: OpenApiResponse(description="Código da DRE obrigatório."),
            500: OpenApiResponse(description="Erro de configuração da EOL."),
            502: OpenApiResponse(description="Falha na integração com a EOL."),
        },
    )
    @action(
        detail=False,
        methods=["get"],
        url_path="unidades-da-dre",
        url_name="unidades-da-dre",
        authentication_classes=[],
        permission_classes=[],
    )
    def unidades_da_dre(self, request) -> Response:
        """Lista unidades de uma DRE sem exigir autenticação."""
        codigo_dre = (request.query_params.get("codigo_dre") or "").strip()
        if not codigo_dre:
            return Response(
                {"detalhe": "Informe o código EOL da DRE."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            unidades = self.service_class().listar_unidades_por_dre(
                codigo_dre
            )
        except EolConfigError as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except (EolIndisponivelError, EolContratoError) as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(UnidadeEolSerializer(unidades, many=True).data)

    @extend_schema(
        summary="Popula polos diretos",
        description=(
            "Consulta as unidades elegíveis na EOL e cria polos de gestão "
            "direta ainda inexistentes. A carga executa no máximo uma vez "
            "por dia."
        ),
        tags=["Polos"],
        request=None,
        responses={
            200: PopularUnidadesDiretasSerializer,
            502: OpenApiResponse(description="Falha na integração com a EOL."),
        },
    )
    @action(detail=False, methods=["post"], url_path="popular")
    def popular(self, request) -> Response:
        """Popula polos diretos a partir das unidades da EOL."""
        try:
            resultado = self.service_class().popular_unidades_diretas()
        except EolConfigError as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        except (EolIndisponivelError, EolContratoError) as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_502_BAD_GATEWAY,
            )
        return Response(
            PopularUnidadesDiretasSerializer(
                {
                    "total_consultados": resultado.total_consultados,
                    "total_novos": resultado.total_novos,
                    "total_ja_existentes": resultado.total_ja_existentes,
                    "unidades_novas": resultado.polos_criados,
                    "executada": resultado.executada,
                    "motivo_ignorada": resultado.motivo_ignorada,
                    "ultima_execucao_em": resultado.ultima_execucao_em,
                }
            ).data
        )

    def perform_create(self, serializer: PoloSerializer) -> None:
        """Cria o polo por meio do serviço de domínio."""
        serializer.instance = self.service_class().criar(
            **serializer.validated_data
        )

    def perform_update(self, serializer: PoloSerializer) -> None:
        """Atualiza o polo por meio do serviço de domínio."""
        serializer.instance = self.service_class().atualizar(
            serializer.instance, **serializer.validated_data
        )

    def perform_destroy(self, instance: Polo) -> None:
        """Recusa a exclusão pelo serviço de domínio."""
        self.service_class().excluir(instance)
