"""ViewSet HTTP do domínio de inscrições."""

from __future__ import annotations

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from drf_spectacular.utils import (
    OpenApiParameter,
    OpenApiResponse,
    OpenApiTypes,
    extend_schema,
    extend_schema_view,
    inline_serializer,
)
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core.utils.paginacao_customizada import PaginacaoCustomizada
from apps.inscricoes.exceptions import InscricaoExistenteError
from apps.inscricoes.api.serializers import (
    EstudanteCpfSerializer,
    InscricaoCadastroSerializer,
    InscricaoDetalheSerializer,
    InscricaoHistoricoSerializer,
    InscricaoListagemSerializer,
    ParticipanteRedeSerializer,
    PoloElegivelSerializer,
)
from apps.inscricoes.models import Inscricao
from apps.inscricoes.permissions import PermissaoInscricaoParticipante, PermissaoVisualizarHistoricoInscricao
from apps.inscricoes.services.inscricao_service import InscricaoService
from apps.integracoes.eol.exceptions import (
    EolConfigError,
    EolContratoError,
    EolIndisponivelError,
)


@extend_schema_view(
    list=extend_schema(
        summary="Lista inscrições",
        tags=["Inscrições"],
        parameters=[
            OpenApiParameter(
                name="tipo_estudante",
                type=OpenApiTypes.STR,
                description="Filtra por tipo de estudante",
                required=False,
            ),
            OpenApiParameter(
                name="polo",
                type=OpenApiTypes.UUID,
                description="Filtra por polo",
                required=False,
            ),
            OpenApiParameter(
                name="codigo_eol",
                type=OpenApiTypes.STR,
                description="Filtra por código EOL",
                required=False,
            ),
            OpenApiParameter(
                name="cpf",
                type=OpenApiTypes.STR,
                description="Filtra por CPF do responsável",
                required=False,
            ),
            OpenApiParameter(
                name="cpf_participante",
                type=OpenApiTypes.STR,
                description="Filtra pelo CPF do participante",
                required=False,
            ),
            OpenApiParameter(
                name="nome_participante",
                type=OpenApiTypes.STR,
                description="Filtra por nome do participante",
                required=False,
            ),
            OpenApiParameter(
                name="grupo",
                type=OpenApiTypes.STR,
                description="Filtra por grupo",
                required=False,
            ),
            OpenApiParameter(
                name="status",
                type=OpenApiTypes.STR,
                description="Filtra por status",
                required=False,
            ),
        ],
    ),
    create=extend_schema(summary="Cria inscrição", tags=["Inscrições"]),
    retrieve=extend_schema(summary="Detalha inscrição", tags=["Inscrições"]),
    update=extend_schema(summary="Atualiza inscrição", tags=["Inscrições"]),
    partial_update=extend_schema(
        summary="Atualiza parcialmente inscrição", tags=["Inscrições"]
    ),
    destroy=extend_schema(summary="Exclui inscrição", tags=["Inscrições"]),
)
class InscricaoViewSet(viewsets.ModelViewSet):
    """Expõe cadastro, gestão e polos elegíveis das inscrições."""

    queryset = Inscricao.objects.select_related("polo", "edicao")
    serializer_class = InscricaoCadastroSerializer
    permission_classes = [PermissaoInscricaoParticipante]
    lookup_field = "uuid"
    pagination_class = PaginacaoCustomizada
    service_class = InscricaoService

    def get_queryset(self):
        """Retorna consulta filtrada na lista e detalhada nas demais ações."""
        if self.action == "list":
            return self.service_class().listar(
                tipo_estudante=self.request.query_params.get("tipo_estudante"),
                polo=self.request.query_params.get("polo"),
                codigo_eol=self.request.query_params.get("codigo_eol"),
                cpf=self.request.query_params.get("cpf"),
                cpf_participante=self.request.query_params.get(
                    "cpf_participante"
                ),
                nome_participante=self.request.query_params.get(
                    "nome_participante"
                ),
                grupo=self.request.query_params.get("grupo"),
                status=self.request.query_params.get("status"),
            )
        return self.queryset

    def get_serializer_class(self):
        """Seleciona o serializer conforme a ação HTTP."""
        if self.action == "list":
            return InscricaoListagemSerializer
        if self.action == "retrieve":
            return InscricaoDetalheSerializer
        return InscricaoCadastroSerializer

    def get_object(self):
        """Converte recurso inexistente em erro de validação da API."""
        try:
            return super().get_object()
        except Http404 as exc:
            raise serializers.ValidationError(
                {"uuid": "Inscrição não encontrada."}
            ) from exc

    def perform_create(self, serializer):
        """Cria a inscrição pelo serviço de domínio."""
        serializer.instance = self.service_class().criar(
            usuario=self.request.user,
            **serializer.validated_data,
        )

    def perform_update(self, serializer):
        """Atualiza a inscrição pelo serviço de domínio."""
        serializer.instance = self.service_class().atualizar(
            serializer.instance,
            usuario=self.request.user,
            **serializer.validated_data,
        )

    def perform_destroy(self, instance):
        """Remove a inscrição registrando o histórico de exclusão."""
        self.service_class().excluir(instance, usuario=self.request.user)

    @extend_schema(
        summary="Cancela inscrição",
        request=None,
        responses=InscricaoDetalheSerializer,
        tags=["Inscrições"],
    )
    @action(detail=True, methods=["post"])
    def cancelar(self, request, *args, **kwargs):
        """Executa o cancelamento manual da inscrição."""
        inscricao = self.get_object()
        inscricao = self.service_class().cancelar(inscricao, usuario=request.user)
        return Response(InscricaoDetalheSerializer(inscricao).data)

    @extend_schema(
        summary="Reativa inscrição",
        request=None,
        responses=InscricaoDetalheSerializer,
        tags=["Inscrições"],
    )
    @action(detail=True, methods=["post"])
    def reativar(self, request, *args, **kwargs):
        """Executa a reativação manual e recalcula o status."""
        inscricao = self.get_object()
        inscricao = self.service_class().reativar(inscricao, usuario=request.user)
        return Response(InscricaoDetalheSerializer(inscricao).data)

    @extend_schema(
        summary="Lista polos oficiais da edição com inscrições abertas",
        parameters=[
            OpenApiParameter(
                name="dre_codigo_eol",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=False,
            ),
            OpenApiParameter(
                name="desabilita_paginacao",
                type=OpenApiTypes.BOOL,
                location=OpenApiParameter.QUERY,
                description="Se true, retorna todos os registros sem paginação.",
            ),
        ],
        responses=PoloElegivelSerializer(many=True),
        tags=["Inscrições"],
    )
    @action(detail=False, methods=["get"], url_path="polos-elegiveis")
    def polos_elegiveis(self, request, *args, **kwargs):
        """Lista polos ativos oficiais da edição com inscrições abertas."""
        polos = self.service_class().listar_polos_elegiveis(
            request.query_params.get("dre_codigo_eol")
        )

        # Paginação automática - validação centralizada em PaginacaoCustomizada
        paginacao = PaginacaoCustomizada()

        resultado_paginado = paginacao.paginate_queryset(
            polos, request, view=self
        )

        serializer = PoloElegivelSerializer(resultado_paginado, many=True)
        return paginacao.get_paginated_response(serializer.data)


    @extend_schema(
        summary="Lista polos que foram oficiais ao menos uma vez",
        responses=PoloElegivelSerializer(many=True),
        tags=["Inscrições"],
        parameters=[
            OpenApiParameter(
                name="desabilita_paginacao",
                type=OpenApiTypes.BOOL,
                location=OpenApiParameter.QUERY,
                description="Se true, retorna todos os registros sem paginação.",
            ),
        ],
    )
    @action(detail=False, methods=["get"], url_path="polos-oficiais")
    def polos_oficiais(self, request, *args, **kwargs):
        """Lista polos oficiais para o filtro da consulta de inscrições."""
        polos = self.service_class().listar_polos_oficiais()

        # Paginação automática - validação centralizada em PaginacaoCustomizada
        paginacao = PaginacaoCustomizada()

        resultado_paginado = paginacao.paginate_queryset(
            polos, request, view=self
        )

        serializer = PoloElegivelSerializer(resultado_paginado, many=True)
        return paginacao.get_paginated_response(serializer.data)

    @extend_schema(
        summary="Consulta participante da rede pelo código EOL",
        parameters=[
            OpenApiParameter(
                name="codigo_eol",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=True,
            ),
            OpenApiParameter(
                name="inscricao",
                type=OpenApiTypes.UUID,
                location=OpenApiParameter.QUERY,
                required=False,
                description=(
                    "Inscrição em edição. Não entra na verificação "
                    "de duplicidade."
                ),
            ),
        ],
        responses={
            200: ParticipanteRedeSerializer,
            400: OpenApiResponse(
                description=(
                    "Código EOL inválido ou inscrição já existente "
                    "na edição vigente."
                )
            ),
            500: OpenApiResponse(description="Erro de configuração da EOL."),
            502: OpenApiResponse(description="Falha na integração com a EOL."),
        },
        tags=["Inscrições"],
    )
    @action(
        detail=False,
        methods=["get"],
        url_path="participante-eol",
        url_name="participante-eol",
    )
    def participante_eol(self, request: Request) -> Response:
        """Devolve o participante enriquecido a partir do código EOL."""
        try:
            participante = self.service_class().consultar_participante_por_eol(
                request.query_params.get("codigo_eol"),
                request.query_params.get("inscricao"),
            )
        except InscricaoExistenteError as exc:
            return Response(
                {"detalhe": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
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
        return Response(ParticipanteRedeSerializer(participante).data)

    @extend_schema(
        summary="Lista os estudantes do CPF do responsável",
        parameters=[
            OpenApiParameter(
                name="cpf",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=True,
            )
        ],
        responses={
            200: EstudanteCpfSerializer(many=True),
            400: OpenApiResponse(
                description="CPF ausente ou sem estudante na EOL."
            ),
            500: OpenApiResponse(description="Erro de configuração da EOL."),
            502: OpenApiResponse(description="Falha na integração com a EOL."),
        },
        tags=["Inscrições"],
    )
    @action(
        detail=False,
        methods=["get"],
        url_path="participante-cpf",
        url_name="participante-cpf",
    )
    def participante_cpf(self, request: Request) -> Response:
        """Devolve os estudantes distintos e a situação da inscrição."""
        try:
            estudantes = (
                self.service_class().listar_estudantes_por_cpf_responsavel(
                    request.query_params.get("cpf")
                )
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
        return Response(EstudanteCpfSerializer(estudantes, many=True).data)

    @extend_schema(
        summary="Verifica inscrição pelo CPF do participante na edição vigente",
        parameters=[
            OpenApiParameter(
                name="cpf_participante",
                type=OpenApiTypes.STR,
                location=OpenApiParameter.QUERY,
                required=True,
            )
        ],
        responses=inline_serializer(
            "VerificarCpfParticipanteResponse",
            fields={"possui_inscricao": serializers.BooleanField()},
        ),
        tags=["Inscrições"],
    )
    @action(
        detail=False,
        methods=["get"],
        url_path="verificar-cpf-participante",
        url_name="verificar-cpf-participante",
    )
    def verificar_cpf_participante(self, request: Request) -> Response:
        """Informa se o CPF já possui inscrição na edição vigente."""
        try:
            existe = self.service_class().existe_inscricao_por_cpf_participante(
                request.query_params.get("cpf_participante")
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc
        return Response({"possui_inscricao": existe})

    @extend_schema(
        summary="Valores de choices do domínio de inscrições",
        request=None,
        responses=inline_serializer(
            "ValoresChoicesResponse",
            fields={
                "grupo_inscricao": serializers.ListField(
                    child=serializers.DictField()
                ),
                "tipo_estudante": serializers.ListField(
                    child=serializers.DictField()
                ),
                "status_inscricao": serializers.ListField(
                    child=serializers.DictField()
                ),
            },
        ),
        tags=["Inscrições"],
    )
    @action(detail=False, methods=["get"], url_path="valores-choices")
    def valores_choices(self, request, *args, **kwargs):
        """Retorna os valores de todas os choices do domínio de inscrições."""
        from apps.core.utils.valores_choices import ValoresChoices

        return Response(ValoresChoices().get_values_inscricoes_choices())
    
    @extend_schema(
        summary="Lista o histórico de alterações da inscrição",
        responses=InscricaoHistoricoSerializer(many=True),
        tags=["Inscrições"],
    )
    @action(detail=True, methods=["get"], url_path="historico", permission_classes=[PermissaoVisualizarHistoricoInscricao])
    def historico(self, request, *args, **kwargs):
        """Retorna o histórico consolidado da inscrição (inclusive se excluída)."""
        registros = self.service_class().listar_historico_por_uuid(
            self.kwargs["uuid"]
        )
        
        # Paginação automática - validação centralizada em PaginacaoCustomizada
        paginacao = PaginacaoCustomizada()
        registros_paginados = paginacao.paginate_queryset(registros, request)

        return paginacao.get_paginated_response(
            InscricaoHistoricoSerializer(registros_paginados, many=True).data
        )
