"""Testes das consultas do serviço de usuários."""

import pytest
from django.contrib.auth.models import Group

from apps.core.models import CargoPermitido, Usuario
from apps.core.services import UsuarioService
from apps.factories import CargoPermitidoFactory, UsuarioFactory

pytestmark = pytest.mark.django_db


def test_listar_sem_filtros_ordena_por_nome_rf_e_pk() -> None:
    """Lista todos os usuários em ordem estável."""
    segundo_rf = UsuarioFactory.create(
        nome_completo="Ana",
        rf="RF-002",
    )
    primeiro_rf = UsuarioFactory.create(
        nome_completo="Ana",
        rf="RF-001",
    )
    outro_nome = UsuarioFactory.create(
        nome_completo="Beatriz",
        rf="RF-003",
    )

    usuarios_criados = {primeiro_rf.pk, segundo_rf.pk, outro_nome.pk}
    resultado = [
        usuario
        for usuario in UsuarioService().listar()
        if usuario.pk in usuarios_criados
    ]

    assert resultado == [primeiro_rf, segundo_rf, outro_nome]


def test_listar_aplica_cada_filtro_e_combina_todos_por_and() -> None:
    """Aplica filtros individuais e retorna apenas a combinação correspondente."""
    cargo = CargoPermitidoFactory.create(codigo_cargo=123)
    outro_cargo = CargoPermitidoFactory.create(codigo_cargo=456)
    perfil = "GESTOR_DICEU"

    def criar_usuario(
        *,
        rf: str,
        nome_completo: str = "Maria da Silva",
        email: str = "maria@example.com",
        cargo_permitido: CargoPermitido = cargo,
        nome_perfil: str = perfil,
    ) -> Usuario:
        usuario = UsuarioFactory.create(
            username=f"usuario-{rf}",
            rf=rf,
            nome_completo=nome_completo,
            email=email,
            cargo_permitido=cargo_permitido,
        )
        grupo, _ = Group.objects.get_or_create(name=nome_perfil)
        usuario.groups.add(grupo)
        return usuario

    esperado = criar_usuario(rf="RF-001")
    nome_diferente = criar_usuario(rf="RF-002", nome_completo="João da Silva")
    rf_diferente = criar_usuario(rf="RF-003")
    cargo_diferente = criar_usuario(
        rf="RF-004",
        cargo_permitido=outro_cargo,
    )
    perfil_diferente = criar_usuario(
        rf="RF-005",
        nome_perfil="GESTOR_CODAE",
    )
    email_diferente = criar_usuario(rf="RF-006", email="outro@outside.test")
    service = UsuarioService()

    assert esperado in service.listar(nome_completo=" Maria ")
    assert nome_diferente not in service.listar(nome_completo=" Maria ")
    assert esperado in service.listar(rf=" RF-001 ")
    assert rf_diferente not in service.listar(rf=" RF-001 ")
    assert esperado in service.listar(cargo=cargo.codigo_cargo)
    assert cargo_diferente not in service.listar(cargo=cargo.codigo_cargo)
    assert esperado in service.listar(perfil_acesso=perfil)
    assert perfil_diferente not in service.listar(perfil_acesso=perfil)
    assert esperado in service.listar(email=" EXAMPLE.COM ")
    assert email_diferente not in service.listar(email=" EXAMPLE.COM ")
    assert list(
        service.listar(
            nome_completo=" Maria ",
            rf=" RF-001 ",
            cargo=cargo.codigo_cargo,
            perfil_acesso=perfil,
            email=" EXAMPLE.COM ",
        )
    ) == [esperado]
