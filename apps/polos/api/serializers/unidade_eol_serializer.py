"""Serializer HTTP do catálogo de unidades da integração EOL."""

from rest_framework import serializers


class UnidadeEolSerializer(serializers.Serializer):
    """Representa uma unidade no contrato público de Polos."""

    codigo_eol = serializers.CharField()
    nome_escola = serializers.CharField()
    sigla_tipo_escola = serializers.CharField()
    nome_dre = serializers.CharField()
    sigla_dre = serializers.CharField()
    codigo_dre = serializers.CharField()
