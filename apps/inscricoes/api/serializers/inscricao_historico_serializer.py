
"""Representação dos metadados próprios do histórico de inscrições."""

from rest_framework import serializers

from apps.core.api.serializers.historico_serializer import HistoricoOperacaoSerializer

class InscricaoHistoricoSerializer(HistoricoOperacaoSerializer):
    inscricao_uuid = serializers.UUIDField()
    participante_nome = serializers.CharField(
        allow_blank=True,
        allow_null=True,
        required=False,
        default=None,
    )
    participante_identificador = serializers.CharField(
        allow_blank=True,
        allow_null=True,
        required=False,
        default=None,
    )
    participante_identificador_tipo = serializers.CharField(
        allow_blank=True,
        allow_null=True,
        required=False,
        default=None,
    )
