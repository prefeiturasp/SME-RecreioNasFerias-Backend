from rest_framework import serializers


class CampoAlteradoSerializer(serializers.Serializer):
    campo = serializers.CharField()
    campo_label = serializers.CharField()
    de = serializers.JSONField(allow_null=True)
    para = serializers.JSONField(allow_null=True)


class HistoricoOperacaoSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    operacao_uuid = serializers.CharField(allow_null=True)
    tipo_operacao = serializers.CharField()
    tipo_operacao_label = serializers.CharField()
    data = serializers.CharField()
    hora = serializers.CharField()
    timestamp = serializers.CharField()
    usuario_nome = serializers.CharField(allow_null=True)
    usuario_identificador = serializers.CharField(allow_null=True)
    usuario_identificador_tipo = serializers.CharField(allow_null=True)
    perfis = serializers.ListField(child=serializers.CharField())
    alteracoes = CampoAlteradoSerializer(many=True)