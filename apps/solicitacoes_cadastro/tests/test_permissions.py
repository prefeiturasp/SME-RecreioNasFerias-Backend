"""Testes das permissões por ação do domínio."""

from types import SimpleNamespace

import pytest
from django.contrib.auth.models import AnonymousUser, Group

from apps.solicitacoes_cadastro.permissions import PermissaoGestaoSolicitacoes

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "perfil,acao,permitido",
    [
        ("ADMINISTRADOR_COCEU", "list", True),
        ("GESTOR_DICEU", "list", True),
        ("GESTOR_POLO", "list", False),
        ("ADMINISTRADOR_COCEU", "update", True),
        ("GESTOR_DICEU", "update", False),
        ("GESTOR_DICEU", "retrieve", True),
        ("GESTOR_DICEU", "metadata", True),
        ("ADMINISTRADOR_COCEU", "aprovar", True),
        ("GESTOR_DICEU", "aprovar", False),
    ],
)
def test_permissao_por_perfil_e_acao(perfil, acao, permitido, usuario):
    grupo, _ = Group.objects.get_or_create(name=perfil)
    usuario.groups.add(grupo)
    request = SimpleNamespace(user=usuario)
    view = SimpleNamespace(action=acao)

    assert (
        PermissaoGestaoSolicitacoes().has_permission(request, view)
        is permitido
    )


def test_permissao_rejeita_usuario_anonimo():
    request = SimpleNamespace(user=AnonymousUser())

    assert not PermissaoGestaoSolicitacoes().has_permission(
        request, SimpleNamespace(action="list")
    )
