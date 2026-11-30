"""Endpoint de consulta do catálogo de cargos de usuários."""

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.services import CargoService
from apps.integracoes.eol.exceptions import (
    EolConfigError,
    EolContratoError,
    EolIndisponivelError,
)


class CargosView(APIView):
    """Expõe o catálogo de cargos utilizado no contexto de usuários."""

    @extend_schema(
        tags=["Usuários"],
        summary="Lista cargos disponíveis",
        description=(
            "Retorna o payload do catálogo de cargos consultado na EOL. "
            "Quando não houver cargos cadastrados, retorna uma lista vazia."
        ),
        responses={
            200: OpenApiResponse(
                response=serializers.ListField(
                    child=serializers.DictField()
                ),
                description="Lista de cargos retornada pela EOL.",
            ),
            401: OpenApiResponse(description="Não autenticado."),
            403: OpenApiResponse(description="Sem permissão para consultar."),
            500: OpenApiResponse(description="Configuração da EOL inválida."),
            502: OpenApiResponse(description="Falha na integração com a EOL."),
        },
    )
    def get(self, request: Request) -> Response:
        """Retorna os cargos sem ocultar falhas da integração."""
        try:
            cargos = CargoService().listar_cargos()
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
            cargos if cargos is not None else [],
            status=status.HTTP_200_OK,
        )
