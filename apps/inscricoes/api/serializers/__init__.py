"""Serializers HTTP do domínio de inscrições."""

from apps.inscricoes.api.serializers.estudante_cpf_serializer import (
    EstudanteCpfSerializer,
)
from apps.inscricoes.api.serializers.inscricao_historico_serializer import (
    InscricaoHistoricoSerializer,
)
from apps.inscricoes.api.serializers.inscricao_serializer import (
    InscricaoCadastroSerializer,
    InscricaoDetalheSerializer,
    InscricaoListagemSerializer,
    PoloElegivelSerializer,
)
from apps.inscricoes.api.serializers.participante_rede_serializer import (
    ParticipanteRedeSerializer,
)

__all__ = [
    "InscricaoDetalheSerializer",
    "InscricaoCadastroSerializer",
    "InscricaoListagemSerializer",
    "ParticipanteRedeSerializer",
    "PoloElegivelSerializer",
    "InscricaoHistoricoSerializer",
    "EstudanteCpfSerializer",
]
