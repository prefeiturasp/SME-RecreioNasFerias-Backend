"""Smoke tests dos modelos base do `core`."""

import uuid

import pytest

from apps.core.models import CargoPermitido, Usuario

pytestmark = pytest.mark.django_db

TEST_RF = "0000001"
TEST_EMAIL = "usuario.teste@example.test"
TEST_AUTH_INPUT = "credencial-teste"


def test_cargo_semeado_permanece_permitido_para_login() -> None:
    """Cargos da whitelist legada ficam aptos ao login por cargo."""
    cargo = CargoPermitido.objects.get(codigo_cargo=2640)

    assert cargo.eh_cargo_permitido_para_login is True


def test_modelo_base_define_timestamps() -> None:
    """Verifica se o modelo base preenche identificadores e timestamps."""
    cargo = CargoPermitido.objects.create(
        codigo_cargo=8800101,
        descricao_cargo="CARGO TESTE",
    )

    assert cargo.id is not None
    assert isinstance(cargo.uuid, uuid.UUID)
    assert cargo.criado_em is not None
    assert cargo.atualizado_em is not None


@pytest.mark.parametrize(
    ("descricao", "representacao_esperada"),
    [
        ("CARGO TESTE", "8800102 - CARGO TESTE"),
        ("", "8800102"),
    ],
)
def test_cargo_permitido_tem_representacao_textual(
    descricao: str,
    representacao_esperada: str,
) -> None:
    """Formata o código com descrição ou retorna somente o código."""
    cargo = CargoPermitido(
        codigo_cargo=8800102,
        descricao_cargo=descricao,
    )

    assert str(cargo) == representacao_esperada


def test_usuario_manager_cria_usuario_por_rf() -> None:
    """Garante criação de usuário com username padrão e RF armazenado."""
    cargo = CargoPermitido.objects.create(
        codigo_cargo=8800101,
        descricao_cargo="CARGO TESTE",
    )
    usuario = Usuario.objects.create_user(
        TEST_RF,
        TEST_EMAIL,
        TEST_AUTH_INPUT,
        rf=TEST_RF,
        cargo_permitido=cargo,
    )

    assert usuario.rf == TEST_RF
    assert usuario.username == TEST_RF
    assert usuario.email == TEST_EMAIL
    assert usuario.cargo_permitido == cargo
    assert usuario.check_password(TEST_AUTH_INPUT) is True
    assert str(usuario) == TEST_RF
