"""Permissões do domínio de solicitações de cadastro."""

from rest_framework.permissions import BasePermission
from rest_framework.request import Request


class PermissaoGestaoSolicitacoes(BasePermission):
    """Aplica autorização conforme a ação e o perfil RBAC do usuário."""

    def has_permission(self, request: Request, view) -> bool:
        """Permite leitura a gestores e escrita somente ao administrador."""
        user = request.user
        if not user or not user.is_authenticated:
            return False
        perfis = set(user.groups.values_list("name", flat=True))

        action = getattr(view, "action", None)
        if action in {"list", "retrieve", "metadata"}:
            return bool(perfis & {"ADMINISTRADOR_COCEU", "GESTOR_DICEU"})
        return "ADMINISTRADOR_COCEU" in perfis
