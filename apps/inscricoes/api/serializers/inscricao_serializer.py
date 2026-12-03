"""Contratos HTTP de cadastro e consulta de inscrições."""

from rest_framework import serializers

from apps.core.utils.cpf import anonimizar_cpf
from apps.edicoes.api.serializers.edicao_serializer import (
    EdicaoResumoSerializer,
)
from apps.inscricoes.constants import Deficiencias, ProblemasSaude
from apps.inscricoes.models import Inscricao
from apps.inscricoes.validators import calcular_idade_em_anos_meses_dias
from apps.polos.api.serializers.polo_serializer import PoloResumoSerializer
from apps.polos.models import Polo


class InscricaoCadastroSerializer(serializers.ModelSerializer):
    """Contrato de entrada e saída do formulário de inscrições."""

    deficiencias = serializers.ListField(
        child=serializers.ChoiceField(choices=Deficiencias.choices),
        required=False,
    )
    problemas_saude = serializers.ListField(
        child=serializers.ChoiceField(choices=ProblemasSaude.choices),
        required=False,
    )

    polo = serializers.SlugRelatedField(
        slug_field="uuid",
        queryset=Polo.objects.all(),
        allow_null=True,
        required=False,
    )
    edicao = serializers.SlugRelatedField(
        slug_field="uuid",
        read_only=True,
    )

    grupo_label = serializers.CharField(
        source="get_grupo_display", read_only=True, allow_null=True
    )

    tipo_estudante_label = serializers.CharField(
        source="get_tipo_estudante_display", read_only=True, allow_null=True
    )
    tipo_escola_label = serializers.CharField(
        source="get_tipo_escola_display", read_only=True, allow_null=True
    )

    status_label = serializers.CharField(
        source="get_status_display", read_only=True, allow_null=True
    )
    idade = serializers.IntegerField(read_only=True, allow_null=True)
    aluno_rede_municipal = serializers.BooleanField(read_only=True)
    pode_ir_embora_sozinho = serializers.BooleanField(
        allow_null=True, required=False
    )
    autoriza_uso_piscina = serializers.BooleanField(
        allow_null=True, required=False
    )
    responsavel_legal_realiza_inscricao = serializers.BooleanField(
        allow_null=True, required=False
    )
    responsavel_pela_inscricao_nome = serializers.CharField(
        max_length=255,
        allow_null=True,
        allow_blank=True,
        required=False,
    )
    responsavel_pela_inscricao_cpf = serializers.CharField(
        max_length=14,
        allow_null=True,
        allow_blank=True,
        required=False,
    )

    class Meta:
        """Configuração do contrato do formulário de inscrições."""

        model = Inscricao
        fields = (
            "uuid",
            "edicao",
            "polo",
            "tipo_estudante",
            "tipo_estudante_label",
            "aluno_rede_municipal",
            "grupo",
            "grupo_label",
            "codigo_eol",
            "cpf",
            "cpf_participante",
            "nome_participante",
            "data_nascimento",
            "idade",
            "responsavel_nome",
            "responsavel_nome_social",
            "responsavel_legal_realiza_inscricao",
            "responsavel_pela_inscricao_nome",
            "responsavel_pela_inscricao_cpf",
            "cep",
            "tipo_logradouro",
            "logradouro",
            "numero",
            "complemento",
            "bairro",
            "cidade",
            "telefone_contato_1",
            "telefone_contato_2",
            "email",
            "dre_codigo_eol",
            "dre_nome",
            "status",
            "status_label",
            "ativo",
            # informações de saúde
            "possui_deficiencia",
            "deficiencias",
            "outra_deficiencia",
            "possui_problema_saude",
            "problemas_saude",
            "outro_problema_saude",
            "usuario_medicacao_ou_tratamento_continuo",
            "medicacao_ou_tratamento_continuo",
            "possui_restricao_medicamento_pronto_atendimento",
            "restricao_medicamento_pronto_atendimento",
            "possui_convenio_medico",
            "convenio_medico",
            "tipo_escola",
            "tipo_escola_label",
            "unidade_educacional",
            "unidade_educacional_codigo_eol",
            "unidade_educacional_tipo",
            "nome_turma",
            "ano",
            "pode_ir_embora_sozinho",
            "responsavel_retirada",
            "autoriza_uso_piscina",
        )
        read_only_fields = (
            "uuid",
            "status",
            "ativo",
            "idade",
            "aluno_rede_municipal",
        )

    def validate_responsavel_pela_inscricao_nome(
        self, valor: str | None
    ) -> str:
        """Grava texto vazio quando o nome não é informado."""
        return valor or ""

    def validate_responsavel_pela_inscricao_cpf(
        self, valor: str | None
    ) -> str:
        """Grava texto vazio quando o CPF não é informado."""
        return valor or ""


class InscricaoListagemSerializer(serializers.ModelSerializer):
    """Contrato enxuto da listagem de participantes."""

    cpf_participante_anonimizado = serializers.SerializerMethodField()
    polo = serializers.SlugRelatedField(
        slug_field="uuid", read_only=True, allow_null=True
    )
    polo_nome = serializers.CharField(
        source="polo.nome_polo", read_only=True, allow_null=True
    )
    edicao = EdicaoResumoSerializer(read_only=True, allow_null=True)

    grupo_label = serializers.CharField(
        source="get_grupo_display", read_only=True, allow_null=True
    )

    tipo_estudante_label = serializers.CharField(
        source="get_tipo_estudante_display", read_only=True, allow_null=True
    )

    status_label = serializers.CharField(
        source="get_status_display", read_only=True, allow_null=True
    )

    def get_cpf_participante_anonimizado(
        self, inscricao: Inscricao
    ) -> str | None:
        """Retorna o CPF do participante com exposição parcial dos dígitos."""
        return anonimizar_cpf(inscricao.cpf_participante)

    class Meta:
        """Configuração do contrato de listagem."""

        model = Inscricao
        fields = (
            "uuid",
            "tipo_estudante",
            "tipo_estudante_label",
            "polo",
            "polo_nome",
            "edicao",
            "codigo_eol",
            "cpf",
            "cpf_participante_anonimizado",
            "nome_participante",
            "grupo",
            "grupo_label",
            "status",
            "status_label",
        )
        read_only_fields = fields


class InscricaoDetalheSerializer(InscricaoCadastroSerializer):
    """Contrato de detalhamento da inscrição."""

    idade_detalhada = serializers.SerializerMethodField()
    polo = PoloResumoSerializer(read_only=True, allow_null=True)
    edicao = EdicaoResumoSerializer(read_only=True, allow_null=True)
    grupo_label = serializers.CharField(
        source="get_grupo_display", read_only=True, allow_null=True
    )

    tipo_estudante_label = serializers.CharField(
        source="get_tipo_estudante_display", read_only=True, allow_null=True
    )

    status_label = serializers.CharField(
        source="get_status_display", read_only=True, allow_null=True
    )

    def get_idade_detalhada(self, inscricao: Inscricao) -> str | None:
        """Devolve a idade com anos, meses e dias em formato legível."""
        idade = calcular_idade_em_anos_meses_dias(inscricao.data_nascimento)
        if idade is None:
            return None

        anos, meses, dias = idade
        return (
            f"{anos} {'ano' if anos == 1 else 'anos'}, "
            f"{meses} {'mês' if meses == 1 else 'meses'} e "
            f"{dias} {'dia' if dias == 1 else 'dias'}"
        )

    class Meta(InscricaoCadastroSerializer.Meta):
        """Configuração do contrato somente leitura de detalhe."""

        fields = (*InscricaoCadastroSerializer.Meta.fields, "idade_detalhada")
        read_only_fields = fields


class PoloElegivelSerializer(serializers.ModelSerializer):
    """Polo disponível para seleção no cadastro da inscrição."""

    class Meta:
        """Configuração do contrato de polo elegível."""

        model = Polo
        fields = (
            "uuid",
            "codigo_eol",
            "nome_polo",
            "dre_codigo_eol",
            "dre_nome",
        )
        read_only_fields = fields
