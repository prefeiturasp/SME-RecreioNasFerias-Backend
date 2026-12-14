"""Permissões DRF do domínio de inscrições."""

from apps.core.permissions import PermissaoPorAcao
from rest_framework.permissions import BasePermission


class PermissaoInscricaoParticipante(PermissaoPorAcao):
    """Aplica a matriz RBAC às inscrições de participantes."""

    recurso = "inscricoes_participantes"
    acoes_por_view = {
        "cancelar": "change",
        "reativar": "change",
        "polos_elegiveis": "view",
        "polos_oficiais": "view",
        "participante_eol": "view",
        "participante_cpf": "view",
        "valores_choices": "view",
    }

class PermissaoVisualizarHistoricoInscricao(BasePermission):
    """Permite histórico somente aos perfis COCEU e DICEU."""

    message = (
        "Você não tem permissão para visualizar o histórico da inscrição."
    )
    perfis_permitidos = ("ADMINISTRADOR_COCEU", "GESTOR_DICEU")

    def has_permission(self, request, view) -> bool:
        """Exige autenticação e associação a um dos perfis autorizados."""
        usuario = request.user
        return bool(
            usuario
            and usuario.is_authenticated
            and usuario.groups.filter(name__in=self.perfis_permitidos).exists()
        )