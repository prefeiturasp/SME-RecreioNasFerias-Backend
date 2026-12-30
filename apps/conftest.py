"""Fixtures compartilhadas dos testes da aplicação."""

from datetime import date, timedelta
from itertools import count

import pytest
from django.contrib.auth.models import Group, Permission
from rest_framework.test import APIClient

from apps.factories import (
    DefinicaoPoloFactory,
    EdicaoFactory,
    InscricaoFactory,
    PoloFactory,
    SolicitacaoCadastroNaoServidorFactory,
    UsuarioFactory,
    cpf_valido_para_teste,
)
from apps.inscricoes.constants import TipoEscola, TipoEstudante


@pytest.fixture
def cpf_valido():
    """Disponibiliza CPFs válidos e diferentes em cada chamada do teste."""
    sequencia = count(123456789)
    return lambda: cpf_valido_para_teste(next(sequencia))


@pytest.fixture
def solicitacao_factory():
    """Disponibiliza a factory compartilhada de solicitações."""
    return SolicitacaoCadastroNaoServidorFactory


@pytest.fixture
def cliente_com_perfil(api_client, usuario):
    """Autentica o cliente com o perfil indicado para testes de RBAC."""

    def autenticar(perfil: str):
        grupo, _ = Group.objects.get_or_create(name=perfil)
        usuario.groups.add(grupo)
        api_client.force_authenticate(user=usuario)
        return api_client, usuario

    return autenticar


@pytest.fixture
def perfis_rbac():
    """Lista os perfis institucionais usados nos testes da matriz RBAC."""
    return (
        "ADMINISTRADOR_COCEU",
        "GESTOR_DICEU",
        "GESTOR_CODAE",
        "GESTOR_ASCOM",
        "GESTOR_COGED",
        "GESTOR_POLO",
        "USUARIO_UE",
    )


@pytest.fixture
def criar_usuario_rbac():
    """Cria usuário de teste com grupos e permissões individuais opcionais."""

    def criar(*, perfis=(), permissoes=()):
        usuario = UsuarioFactory.create()
        for perfil in perfis:
            grupo = Group.objects.get(name=perfil)
            usuario.groups.add(grupo)

        if permissoes:
            permissoes_encontradas = Permission.objects.filter(
                content_type__app_label="core",
                codename__in=permissoes,
            )
            codenames_encontrados = set(
                permissoes_encontradas.values_list("codename", flat=True)
            )
            assert codenames_encontrados == set(permissoes)
            usuario.user_permissions.add(*permissoes_encontradas)
        return usuario

    return criar


@pytest.fixture
def inscricao_factory():
    """Disponibiliza a factory local de inscrições."""
    return InscricaoFactory


@pytest.fixture
def inscricao_completa_factory(
    polo_factory,
    edicao_factory,
    definicao_polo_factory,
    inscricao_factory,
):
    """Cria uma inscrição completa vinculada a polo oficialmente definido."""
    contador = [0]

    def criar(**kwargs):
        polo = kwargs.pop("polo", None) or polo_factory()
        edicao = kwargs.pop("edicao", None)
        if edicao is None:
            inicio = date(2099, 1, 1) + timedelta(days=contador[0] * 40)
            contador[0] += 1
            edicao = edicao_factory(
                data_inicio=inicio,
                data_fim=inicio + timedelta(days=20),
                inscricoes_inicio=inicio - timedelta(days=10),
                inscricoes_fim=inicio + timedelta(days=20),
            )
        definicao_polo_factory(
            polo=polo,
            edicao=edicao,
            tipo="oficial",
        )
        dados = {
            "polo": polo,
            "edicao": edicao,
            "dre_codigo_eol": polo.dre_codigo_eol,
            "dre_nome": polo.dre_nome,
        }
        dados.update(kwargs)
        if dados.get("tipo_estudante", TipoEstudante.ESTUDANTE_EXTERNO) == (
            TipoEstudante.ESTUDANTE_EXTERNO
        ):
            dados.setdefault("tipo_escola", TipoEscola.ESTADUAL)
            dados.setdefault("unidade_educacional", "Escola Externa")
            dados.setdefault("nome_turma", "7A")
            dados.setdefault("ano", "7")
            dados.setdefault("pode_ir_embora_sozinho", False)
            dados.setdefault("responsavel_retirada", "Responsável de Teste")
            dados.setdefault("autoriza_uso_piscina", False)
        return inscricao_factory(**dados)

    return criar


@pytest.fixture
def edicao_factory():
    """Disponibiliza a factory de edições para os testes."""
    return EdicaoFactory


@pytest.fixture
def polo_factory():
    """Disponibiliza a factory de polos para os testes."""
    return PoloFactory


@pytest.fixture
def definicao_polo_factory():
    """Disponibiliza a factory de definições de polos."""
    return DefinicaoPoloFactory


@pytest.fixture
def usuario(db):
    """Cria um usuário local para autenticação de testes."""
    return UsuarioFactory.create()


@pytest.fixture
def api_client() -> APIClient:
    """Cria um cliente DRF sem qualquer chamada externa."""
    return APIClient()


@pytest.fixture
def cliente_autenticado(api_client: APIClient, usuario) -> APIClient:
    """Autentica o cliente como Administrador COCEU, sem executar CoreSSO."""
    perfil_admin, _ = Group.objects.get_or_create(name="ADMINISTRADOR_COCEU")
    usuario.groups.add(perfil_admin)
    api_client.force_authenticate(user=usuario)
    return api_client
