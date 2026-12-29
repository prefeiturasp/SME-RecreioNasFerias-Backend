"""Serializer da lista de estudantes do CPF do responsável."""

from __future__ import annotations

from rest_framework import serializers


class EstudanteCpfSerializer(serializers.Serializer):
    """Contrato do estudante exibido na escolha por CPF."""

    codigo_eol = serializers.CharField()
    nome_participante = serializers.CharField()
    data_nascimento = serializers.CharField()
    inscricao_uuid = serializers.CharField(allow_null=True)
    status = serializers.CharField(allow_null=True)
    situacao = serializers.CharField()
    selecionavel = serializers.BooleanField()
