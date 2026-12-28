"""Testes do endpoint de consulta e cadastro de servidores."""

from typing import Any

import pytest
from django.contrib.auth.models import Group, Permission
from rest_framework import status
from rest_framework.test import APIClient

from apps.core.models import CargoPermitido, Usuario
from apps.core.services import UsuarioService
from apps.core.services.usuario_service import ServidorConsultado
from apps.core.validators import (
    MENSAGEM_CARGO_INVALIDO,
    MENSAGEM_RF_INVALIDO,
    MENSAGEM_RF_OBRIGATORIO,
    MENSAGEM_SERVIDOR_DUPLICADO,
)
from apps.factories import CargoPermitidoFactory, UsuarioFactory
from apps.integracoes.eol.adapter import EolAdapter
from apps.integracoes.eol.client import EolClient
from apps.integracoes.eol.exceptions import (
    ConsultaServidorIndisponivelError,
    EolConfigError,
    ServidorNaoEncontradoError,
)
from apps.integracoes.eol.tests.test_client import FakeResponse, FakeSession

pytestmark = pytest.mark.django_db

URL_USUARIOS = "/api/v1/servidores/"
URL_CONSULTA = "/api/v1/servidores/consulta/"
URL_ALTERAR_STATUS = "/api/v1/servidores/{uuid}/alterar_status/"
DETALHE_NAO_AUTENTICADO = "Credenciais de autenticacao nao foram informadas."
DETALHE_SEM_PERMISSAO = "Voce nao tem permissao para executar esta acao."


@pytest.fixture
def cliente_com_permissao_de_consulta(
    api_client: APIClient,
    usuario: Usuario,
) -> APIClient:
    """Autentica usuário com permissão para visualizar usuários."""
    permissao = Permission.objects.get(
        content_type__app_label="core",
        codename="visualizar_usuarios",
    )
    usuario.user_permissions.add(permissao)
    api_client.force_authenticate(user=usuario)
    return api_client


@pytest.fixture
def cliente_com_permissao_de_cadastro(
    api_client: APIClient,
    usuario: Usuario,
) -> APIClient:
    """Autentica usuário com permissão para cadastrar servidores."""
    permissao = Permission.objects.get(
        content_type__app_label="core",
        codename="criar_usuarios",
    )
    usuario.user_permissions.add(permissao)
    api_client.force_authenticate(user=usuario)
    return api_client


@pytest.fixture
def cliente_com_permissao_de_edicao(
    api_client: APIClient,
    usuario: Usuario,
) -> APIClient:
    """Autentica usuário com permissão para editar usuários."""
    permissao = Permission.objects.get(
        content_type__app_label="core",
        codename="editar_usuarios",
    )
    usuario.user_permissions.add(permissao)
    api_client.force_authenticate(user=usuario)
    return api_client


def test_alterar_status_inativa_servidor_sem_excluir_dados_ou_vinculos(
    cliente_com_permissao_de_edicao: APIClient,
) -> None:
    """Inativa por UUID e mantém o registro e seus grupos."""
    servidor = UsuarioFactory.create()
    grupo, _ = Group.objects.get_or_create(name="GESTOR_DICEU")
    servidor.groups.add(grupo)

    response = cliente_com_permissao_de_edicao.post(
        URL_ALTERAR_STATUS.format(uuid=servidor.uuid),
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    servidor.refresh_from_db()
    assert servidor.is_active is False
    assert servidor.groups.filter(pk=grupo.pk).exists()


def test_alterar_status_ativa_servidor_inativo(
    cliente_com_permissao_de_edicao: APIClient,
) -> None:
    """Ativa por UUID quando o servidor estava inativo."""
    servidor = UsuarioFactory.create(is_active=False)

    response = cliente_com_permissao_de_edicao.post(
        URL_ALTERAR_STATUS.format(uuid=servidor.uuid),
    )

    assert response.status_code == status.HTTP_204_NO_CONTENT
    servidor.refresh_from_db()
    assert servidor.is_active is True


def test_alterar_status_exige_permissao_de_edicao(
    cliente_com_permissao_de_cadastro: APIClient,
) -> None:
    """Permissão de cadastro não autoriza alterar status de servidores."""
    servidor = UsuarioFactory.create()

    response = cliente_com_permissao_de_cadastro.post(
        URL_ALTERAR_STATUS.format(uuid=servidor.uuid),
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    servidor.refresh_from_db()
    assert servidor.is_active is True


def test_filtra_usuarios_por_todos_os_parametros(
    cliente_com_permissao_de_consulta: APIClient,
) -> None:
    """Combina filtros e retorna os dados essenciais do usuário."""
    cargo = CargoPermitidoFactory.create()
    perfil, _ = Group.objects.get_or_create(name="GESTOR_DICEU")
    outro_perfil, _ = Group.objects.get_or_create(name="OUTRO_PERFIL")
    usuario = UsuarioFactory.create(
        rf="RF1234567",
        nome_completo="Ana da Silva",
        email="ana.silva@example.org",
        cpf="12345678901",
        unidade_lotacao="COCEU",
        cargo_permitido=cargo,
    )
    usuario.groups.add(perfil)
    outro_usuario = UsuarioFactory.create(
        nome_completo="Ana Souza",
        email="ana.souza@example.org",
    )
    outro_usuario.groups.add(outro_perfil)

    response = cliente_com_permissao_de_consulta.get(
        URL_USUARIOS,
        {
            "nome_completo": "ana",
            "rf": "RF1234567",
            "cargo": cargo.codigo_cargo,
            "perfil_acesso": perfil.name,
            "email": "EXAMPLE.ORG",
        },
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["count"] == 1
    assert response.data["results"] == [
        {
            "uuid": str(usuario.uuid),
            "rf": "RF1234567",
            "nome_completo": "Ana da Silva",
            "email": "ana.silva@example.org",
            "cpf": "12345678901",
            "cpf_anonimizado": "123.XXX.XXX-01",
            "unidade_lotacao": "COCEU",
            "is_active": True,
            "cargo": {
                "uuid": str(cargo.uuid),
                "codigo_cargo": cargo.codigo_cargo,
                "descricao_cargo": cargo.descricao_cargo,
            },
            "perfis": [{"codigo": "GESTOR_DICEU", "nome": "Gestor DICEU"}],
        }
    ]


def test_filtra_usuarios_por_perfil(
    cliente_com_permissao_de_consulta: APIClient,
) -> None:
    """Filtra somente usuários associados ao grupo informado."""
    perfil, _ = Group.objects.get_or_create(name="GESTOR_DICEU")
    outro_perfil, _ = Group.objects.get_or_create(name="GESTOR_CODAE")
    usuario_com_perfil = UsuarioFactory.create(rf="RF1111111")
    usuario_com_outro_perfil = UsuarioFactory.create(rf="RF2222222")
    usuario_com_perfil.groups.add(perfil)
    usuario_com_outro_perfil.groups.add(outro_perfil)

    response = cliente_com_permissao_de_consulta.get(
        URL_USUARIOS,
        {"perfil_acesso": perfil.name},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["count"] == 1
    assert response.data["results"][0]["uuid"] == str(usuario_com_perfil.uuid)


def test_filtra_usuarios_por_unidade_lotacao(
    cliente_com_permissao_de_consulta: APIClient,
) -> None:
    """Filtra a lotação pelo trecho enviado, sem diferenciar maiúsculas."""
    esperado = UsuarioFactory.create(
        rf="RF3333333",
        unidade_lotacao="COORDENADORIA COCEU",
    )
    UsuarioFactory.create(rf="RF4444444", unidade_lotacao="DICEU")

    response = cliente_com_permissao_de_consulta.get(
        URL_USUARIOS,
        {"unidade_lotacao": "coceU"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["count"] == 1
    assert response.data["results"][0]["uuid"] == str(esperado.uuid)
    assert response.data["results"][0]["unidade_lotacao"] == (
        "COORDENADORIA COCEU"
    )


def test_listagem_rejeita_cargo_nao_numerico(
    cliente_com_permissao_de_consulta: APIClient,
) -> None:
    """Recusa o filtro de cargo quando o valor não é numérico."""
    response = cliente_com_permissao_de_consulta.get(
        URL_USUARIOS,
        {"cargo": "abc"},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {"detalhe": MENSAGEM_CARGO_INVALIDO}


def _consulta_ana(
    _self: UsuarioService,
    _rf: str | None,
) -> ServidorConsultado:
    """Devolve a ficha fixa usada pelos testes da API."""
    return ServidorConsultado(
        rf="8080640",
        nome_completo="ANA SILVA",
        unidade_lotacao="COCEU",
        codigo_cargo=2640,
        descricao_cargo="ASSISTENTE TECNICO DE EDUCACAO I",
        email="ana@example.org",
        cpf="12345678901",
    )


def _configurar_eol(settings: Any) -> None:
    """Aponta a integração EOL para o client falso dos testes."""
    settings.AUTH_API_BASE_URL = "https://eol.exemplo.gov.br"
    settings.AUTH_API_EOL_KEY = "api-key"
    settings.AUTH_API_CONNECT_TIMEOUT_SECONDS = 5
    settings.AUTH_API_TIMEOUT_SECONDS = 60


def _usar_resposta_eol(
    monkeypatch: pytest.MonkeyPatch,
    resposta: FakeResponse,
) -> None:
    """Faz o serviço usar o client real com a resposta HTTP informada."""

    def _fabrica(*_args: object, **_kwargs: object) -> EolAdapter:
        return EolAdapter(client=EolClient(session=FakeSession(resposta)))

    monkeypatch.setattr(
        "apps.core.services.usuario_service.EolAdapter",
        _fabrica,
    )


def _resposta_servidor_encontrado(rf: str) -> FakeResponse:
    """Monta um HTTP 200 da EOL com o servidor localizado."""
    payload = {
        "rf": rf,
        "cpf": "12345678901",
        "email": "ana@example.org",
        "cargos": [
            {
                "codigoCargo": 2640,
                "descricaoCargo": "ASSISTENTE TECNICO DE EDUCACAO I",
                "codigoUnidade": "121000",
                "descricaoUnidade": "COCEU",
                "codigoDre": "121000",
                "contratoExterno": False,
            }
        ],
        "nome": "ANA SILVA",
        "inexistenteEol": False,
    }
    return FakeResponse(status_code=200, data=payload, content=b"{}")


def test_consulta_servidor_por_rf(
    cliente_com_permissao_de_consulta: APIClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Devolve os dados somente leitura recuperados na EOL."""
    monkeypatch.setattr(UsuarioService, "consultar_por_rf", _consulta_ana)

    response = cliente_com_permissao_de_consulta.get(
        URL_CONSULTA,
        {"rf": "8080640"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data == {
        "rf": "8080640",
        "nome_completo": "ANA SILVA",
        "unidade_lotacao": "COCEU",
        "cargo": {
            "codigo_cargo": 2640,
            "descricao_cargo": "ASSISTENTE TECNICO DE EDUCACAO I",
        },
        "email": "ana@example.org",
        "cpf": "12345678901",
    }


@pytest.mark.parametrize("parametros", [{}, {"rf": "   "}])
def test_consulta_exige_rf(
    cliente_com_permissao_de_consulta: APIClient,
    parametros: dict[str, str],
) -> None:
    """RF ausente ou em branco pede a revisão do número informado."""
    response = cliente_com_permissao_de_consulta.get(URL_CONSULTA, parametros)

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {"detalhe": MENSAGEM_RF_OBRIGATORIO}


@pytest.mark.parametrize("rf", ["12a4567", "12345678"])
def test_consulta_rejeita_rf_fora_do_tamanho(
    cliente_com_permissao_de_consulta: APIClient,
    rf: str,
) -> None:
    """RF com letra ou com mais de 7 dígitos não segue para a EOL."""
    response = cliente_com_permissao_de_consulta.get(
        URL_CONSULTA,
        {"rf": rf},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {"detalhe": MENSAGEM_RF_INVALIDO}


@pytest.mark.parametrize("rf", ["12a4567", "12345678"])
def test_cadastro_rejeita_rf_fora_do_tamanho(
    cliente_com_permissao_de_cadastro: APIClient,
    rf: str,
) -> None:
    """Cadastro com RF inválido responde 400 antes da consulta na EOL."""
    Group.objects.get_or_create(name="GESTOR_DICEU")

    response = cliente_com_permissao_de_cadastro.post(
        URL_USUARIOS,
        {"rf": rf, "tipo_perfil": "GESTOR_DICEU"},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {"detalhe": MENSAGEM_RF_INVALIDO}


@pytest.mark.parametrize(
    ("erro", "status_esperado"),
    [
        (ServidorNaoEncontradoError(), status.HTTP_404_NOT_FOUND),
        (ConsultaServidorIndisponivelError(), status.HTTP_502_BAD_GATEWAY),
        (
            EolConfigError("configuração"),
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        ),
    ],
)
def test_consulta_expoe_falhas_da_eol(
    cliente_com_permissao_de_consulta: APIClient,
    monkeypatch: pytest.MonkeyPatch,
    erro: Exception,
    status_esperado: int,
) -> None:
    """Informa RF ausente, falha da consulta ou configuração inválida."""

    def _falhar(_self: UsuarioService, _rf: str | None) -> ServidorConsultado:
        raise erro

    monkeypatch.setattr(UsuarioService, "consultar_por_rf", _falhar)

    response = cliente_com_permissao_de_consulta.get(
        URL_CONSULTA,
        {"rf": "8080640"},
    )

    assert response.status_code == status_esperado
    assert response.data == {"detalhe": str(erro)}


def test_cadastra_servidor_com_perfil_e_cargo_permitido(
    cliente_com_permissao_de_cadastro: APIClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Grava os dados da EOL, o grupo do perfil e o cargo já permitido."""
    cargo = CargoPermitido.objects.get(codigo_cargo=2640)
    Group.objects.get_or_create(name="GESTOR_DICEU")
    monkeypatch.setattr(UsuarioService, "consultar_por_rf", _consulta_ana)

    response = cliente_com_permissao_de_cadastro.post(
        URL_USUARIOS,
        {"rf": "7070707", "tipo_perfil": "GESTOR_DICEU"},
        format="json",
    )

    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["rf"] == "7070707"
    assert response.data["nome_completo"] == "ANA SILVA"
    assert response.data["email"] == "ana@example.org"
    assert response.data["cpf"] == "12345678901"
    assert response.data["unidade_lotacao"] == "COCEU"
    assert response.data["cargo"]["codigo_cargo"] == cargo.codigo_cargo
    assert response.data["perfis"] == [
        {"codigo": "GESTOR_DICEU", "nome": "Gestor DICEU"}
    ]
    salvo = Usuario.objects.get(rf="7070707")
    assert salvo.unidade_lotacao == "COCEU"
    assert salvo.cargo_permitido == cargo
    assert list(salvo.groups.values_list("name", flat=True)) == [
        "GESTOR_DICEU"
    ]


def test_cadastro_rejeita_rf_duplicado(
    cliente_com_permissao_de_cadastro: APIClient,
    usuario: Usuario,
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
) -> None:
    """Busca o RF já cadastrado e, ao salvar, repete a frase do toast.

    Salvar e Salvar e Cadastrar Novo enviam este mesmo POST.
    """
    _configurar_eol(settings)
    permissao = Permission.objects.get(
        content_type__app_label="core",
        codename="visualizar_usuarios",
    )
    usuario.user_permissions.add(permissao)
    UsuarioFactory.create(rf="7070707", username="usuario-7070707")
    Group.objects.get_or_create(name="GESTOR_DICEU")
    _usar_resposta_eol(
        monkeypatch,
        _resposta_servidor_encontrado("7070707"),
    )

    consulta = cliente_com_permissao_de_cadastro.get(
        URL_CONSULTA,
        {"rf": "7070707"},
    )
    response = cliente_com_permissao_de_cadastro.post(
        URL_USUARIOS,
        {"rf": "7070707", "tipo_perfil": "GESTOR_DICEU"},
        format="json",
    )

    assert consulta.status_code == status.HTTP_200_OK
    assert consulta.data["nome_completo"] == "ANA SILVA"
    assert consulta.data["rf"] == "7070707"
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {
        "detalhe": "Já existe servidor cadastrado com este RF.",
    }
    assert (
        MENSAGEM_SERVIDOR_DUPLICADO
        == "Já existe servidor cadastrado com este RF."
    )


@pytest.mark.parametrize(
    "resposta",
    [
        FakeResponse(
            status_code=601,
            data=(
                "Sem informações na base de dados para o "
                "Código Rf informado"
            ),
            content=(
                b'"Sem informa\xc3\xa7\xc3\xb5es na base de dados '
                b'para o C\xc3\xb3digo Rf informado"'
            ),
        ),
        FakeResponse(
            status_code=200,
            data={
                "rf": "0000001",
                "cpf": "",
                "email": "",
                "cargos": None,
                "nome": "",
                "inexistenteEol": True,
            },
            content=b"{}",
        ),
    ],
)
def test_consulta_rf_ausente_na_eol_informa_servidor_nao_encontrado(
    cliente_com_permissao_de_consulta: APIClient,
    monkeypatch: pytest.MonkeyPatch,
    settings: Any,
    resposta: FakeResponse,
) -> None:
    """RF sem cadastro na EOL usa a mensagem de servidor não encontrado."""
    _configurar_eol(settings)
    _usar_resposta_eol(monkeypatch, resposta)

    response = cliente_com_permissao_de_consulta.get(
        URL_CONSULTA,
        {"rf": "0000001"},
    )

    mensagem = "Não foi possível encontrar o servidor com o RF informado."
    assert ServidorNaoEncontradoError.default_message == mensagem
    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.data == {"detalhe": mensagem}


def test_cadastro_rejeita_perfil_fora_do_catalogo(
    cliente_com_permissao_de_cadastro: APIClient,
) -> None:
    """Recusa código que /api/v1/perfis/ não publica."""
    response = cliente_com_permissao_de_cadastro.post(
        URL_USUARIOS,
        {"rf": "7070707", "tipo_perfil": "GESTOR_COSERV"},
        format="json",
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert "GESTOR_COSERV" in response.data["detalhe"]


@pytest.mark.parametrize(
    ("metodo", "url"),
    [
        ("get", URL_USUARIOS),
        ("get", URL_CONSULTA),
        ("post", URL_USUARIOS),
    ],
)
def test_servidores_exige_autenticacao(
    api_client: APIClient,
    metodo: str,
    url: str,
) -> None:
    """Recusa chamada sem credencial."""
    response = getattr(api_client, metodo)(url)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    assert response.data == {"detalhe": DETALHE_NAO_AUTENTICADO}


def test_listagem_e_consulta_exigem_permissao_de_visualizar(
    api_client: APIClient,
    usuario: Usuario,
) -> None:
    """Usuário autenticado sem a permissão não lista nem consulta."""
    api_client.force_authenticate(user=usuario)

    listagem = api_client.get(URL_USUARIOS)
    consulta = api_client.get(URL_CONSULTA, {"rf": "8080640"})

    assert listagem.status_code == status.HTTP_403_FORBIDDEN
    assert consulta.status_code == status.HTTP_403_FORBIDDEN
    assert listagem.data == {"detalhe": DETALHE_SEM_PERMISSAO}
    assert consulta.data == {"detalhe": DETALHE_SEM_PERMISSAO}


def test_cadastro_exige_permissao_de_criar(
    cliente_com_permissao_de_consulta: APIClient,
) -> None:
    """Quem só visualiza usuários não consegue cadastrar."""
    response = cliente_com_permissao_de_consulta.post(
        URL_USUARIOS,
        {"rf": "8080640", "tipo_perfil": "GESTOR_DICEU"},
        format="json",
    )

    assert response.status_code == status.HTTP_403_FORBIDDEN
    assert response.data == {"detalhe": DETALHE_SEM_PERMISSAO}


def test_consulta_e_atualiza_perfil_do_servidor(
    cliente_autenticado: APIClient,
) -> None:
    servidor = UsuarioFactory.create(
        nome_completo="Ana Silva",
        email="ana@example.org",
        cpf="12345678901",
        unidade_lotacao="COCEU",
        cargo_permitido=CargoPermitidoFactory.create(),
    )
    servidor.groups.add(Group.objects.get(name="ADMINISTRADOR_COCEU"))
    url = f"{URL_USUARIOS}{servidor.uuid}/"

    consulta = cliente_autenticado.get(url)
    assert consulta.status_code == status.HTTP_200_OK
    assert consulta.data["uuid"] == str(servidor.uuid)
    assert consulta.data["perfis"][0]["codigo"] == "ADMINISTRADOR_COCEU"

    resposta = cliente_autenticado.put(
        url,
        {"tipo_perfil": "GESTOR_DICEU", "rf": "1111111", "cpf": "00000000000"},
        format="json",
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.data == {
        **consulta.data,
        "perfis": [{"codigo": "GESTOR_DICEU", "nome": "Gestor DICEU"}],
    }
    servidor = Usuario.objects.get(pk=servidor.pk)
    assert servidor.has_perm("core.visualizar_usuarios")
    assert not servidor.has_perm("core.editar_usuarios")


@pytest.mark.parametrize("dados", [{}, {"tipo_perfil": "INVALIDO"}])
def test_atualizacao_rejeita_perfil_invalido(
    cliente_autenticado: APIClient, dados: dict[str, str]
) -> None:
    servidor = UsuarioFactory.create()
    servidor.groups.add(Group.objects.get(name="GESTOR_DICEU"))

    resposta = cliente_autenticado.patch(
        f"{URL_USUARIOS}{servidor.uuid}/", dados, format="json"
    )

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert list(servidor.groups.values_list("name", flat=True)) == [
        "GESTOR_DICEU"
    ]


def test_atualizacao_exige_permissao_de_editar(
    cliente_com_permissao_de_consulta: APIClient,
) -> None:
    servidor = UsuarioFactory.create()

    resposta = cliente_com_permissao_de_consulta.put(
        f"{URL_USUARIOS}{servidor.uuid}/",
        {"tipo_perfil": "GESTOR_DICEU"},
        format="json",
    )

    assert resposta.status_code == status.HTTP_403_FORBIDDEN
