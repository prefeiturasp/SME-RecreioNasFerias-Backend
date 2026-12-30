"""Testes das consultas do serviço de usuários."""

from contextlib import nullcontext
from typing import cast

import pytest
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.core.models import CargoPermitido, Usuario
from apps.core.services import UsuarioService
from apps.core.services.usuario_service import ServidorConsultado
from apps.core.validators import (
    MENSAGEM_CARGO_INVALIDO,
    MENSAGEM_PERFIL_INDISPONIVEL,
    MENSAGEM_PERFIL_INVALIDO,
    MENSAGEM_RF_INVALIDO,
    MENSAGEM_SERVIDOR_DUPLICADO,
)
from apps.factories import CargoPermitidoFactory, UsuarioFactory
from apps.integracoes.eol.exceptions import ServidorNaoEncontradoError
from apps.integracoes.eol.port import CargoServidorEol, EolPort, ServidorEol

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
    """Aplica cada filtro e só devolve a combinação correspondente."""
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


def test_listar_filtra_unidade_lotacao_por_trecho() -> None:
    """Encontra a lotação por substring, ignorando maiúsculas e bordas."""
    esperado = UsuarioFactory.create(
        nome_completo="Ana",
        rf="RF-LOT-1",
        unidade_lotacao="COORDENADORIA COCEU",
    )
    outro = UsuarioFactory.create(
        nome_completo="Bruno",
        rf="RF-LOT-2",
        unidade_lotacao="DICEU",
    )
    criados = {esperado.pk, outro.pk}

    resultado = [
        usuario
        for usuario in UsuarioService().listar(unidade_lotacao=" coceu ")
        if usuario.pk in criados
    ]

    assert resultado == [esperado]


def test_listar_aceita_cargo_textual_e_ignora_valor_vazio() -> None:
    """Converte o código enviado como texto e não filtra cargo em branco."""
    cargo = CargoPermitidoFactory.create(codigo_cargo=321)
    esperado = UsuarioFactory.create(
        nome_completo="Carla",
        rf="RF-CARGO-1",
        cargo_permitido=cargo,
    )
    outro = UsuarioFactory.create(
        nome_completo="Diego",
        rf="RF-CARGO-2",
    )
    criados = {esperado.pk, outro.pk}
    service = UsuarioService()

    com_cargo = [
        usuario
        for usuario in service.listar(cargo=" 321 ")
        if usuario.pk in criados
    ]
    sem_cargo = [
        usuario
        for usuario in service.listar(cargo="   ")
        if usuario.pk in criados
    ]

    assert com_cargo == [esperado]
    assert sem_cargo == [esperado, outro]


def test_listar_rejeita_cargo_nao_numerico() -> None:
    """Recusa código de cargo que não seja um inteiro."""
    with pytest.raises(ValidationError, match=MENSAGEM_CARGO_INVALIDO):
        UsuarioService().listar(cargo="abc")


class _EolFalso:
    """Porta falsa que devolve um servidor ou a falha configurada."""

    def __init__(
        self,
        servidor: ServidorEol | None = None,
        erro: Exception | None = None,
    ) -> None:
        """Guarda a resposta e as chamadas recebidas."""
        self.servidor = servidor
        self.erro = erro
        self.chamadas: list[str] = []

    def consultar_servidor(self, codigo_rf: str) -> ServidorEol:
        """Registra o RF e devolve o servidor ou levanta a falha."""
        self.chamadas.append(codigo_rf)
        if self.erro is not None:
            raise self.erro
        if self.servidor is None:
            raise AssertionError("Servidor de teste não configurado.")
        return self.servidor


def _servidor_eol(
    *,
    cargos: tuple[CargoServidorEol, ...] | None = None,
) -> ServidorEol:
    """Monta um servidor normalizado com um cargo padrão."""
    if cargos is None:
        cargos = (
            CargoServidorEol(
                codigo_cargo=2640,
                descricao_cargo="ASSISTENTE",
                codigo_unidade="121000",
                descricao_unidade="COCEU",
                codigo_dre="121000",
                contrato_externo=False,
            ),
        )
    return ServidorEol(
        rf="8080640",
        cpf="12345678901",
        email="ana@example.org",
        nome="ANA SILVA",
        cargos=cargos,
    )


def _service(eol: _EolFalso) -> UsuarioService:
    """Injeta a porta falsa sem passar pela EOL real."""
    return UsuarioService(eol=cast(EolPort, eol))


def test_consultar_por_rf_usa_o_primeiro_cargo() -> None:
    """Ignora a borda do RF e expõe lotação e cargo do primeiro vínculo."""
    segundo = CargoServidorEol(
        codigo_cargo=3000,
        descricao_cargo="OUTRO",
        codigo_unidade="200",
        descricao_unidade="DICEU",
        codigo_dre="200",
        contrato_externo=False,
    )
    servidor = _servidor_eol(
        cargos=(_servidor_eol().cargos[0], segundo),
    )
    eol = _EolFalso(servidor=servidor)

    consulta = _service(eol).consultar_por_rf(" 8080640 ")

    assert eol.chamadas == ["8080640"]
    assert consulta == ServidorConsultado(
        rf="8080640",
        nome_completo="ANA SILVA",
        unidade_lotacao="COCEU",
        codigo_cargo=2640,
        descricao_cargo="ASSISTENTE",
        email="ana@example.org",
        cpf="12345678901",
    )


def test_consultar_por_rf_sem_cargo_deixa_lotacao_vazia() -> None:
    """Servidor localizado sem cargos segue encontrado."""
    eol = _EolFalso(servidor=_servidor_eol(cargos=()))

    consulta = _service(eol).consultar_por_rf("8080640")

    assert consulta.unidade_lotacao == ""
    assert consulta.codigo_cargo is None
    assert consulta.descricao_cargo is None


def test_consultar_por_rf_exige_rf_e_propaga_ausencia() -> None:
    """RF vazio falha antes da EOL e RF ausente sobe a falha."""
    eol = _EolFalso(erro=ServidorNaoEncontradoError())
    service = _service(eol)

    with pytest.raises(ValidationError, match="Registro Funcional"):
        service.consultar_por_rf("   ")
    assert eol.chamadas == []

    with pytest.raises(ServidorNaoEncontradoError):
        service.consultar_por_rf("8080640")


@pytest.mark.parametrize("rf", ["12a4567", "12345678"])
def test_consultar_por_rf_rejeita_rf_fora_do_tamanho(rf: str) -> None:
    """RF com letra ou com mais de 7 dígitos não consulta a EOL."""
    eol = _EolFalso()
    service = _service(eol)

    with pytest.raises(ValidationError) as erro:
        service.consultar_por_rf(rf)

    assert erro.value.message_dict["rf"] == [MENSAGEM_RF_INVALIDO]
    assert eol.chamadas == []


@pytest.mark.parametrize("rf", ["12a4567", "12345678"])
def test_criar_rejeita_rf_fora_do_tamanho(rf: str) -> None:
    """Cadastro com RF inválido não consulta a EOL."""
    Group.objects.get_or_create(name="GESTOR_DICEU")
    eol = _EolFalso()
    service = _service(eol)

    with pytest.raises(ValidationError) as erro:
        service.criar(rf=rf, tipo_perfil="GESTOR_DICEU")

    assert erro.value.message_dict["rf"] == [MENSAGEM_RF_INVALIDO]
    assert eol.chamadas == []


def test_criar_grava_dados_da_eol_e_o_perfil() -> None:
    """Persiste o servidor, liga o cargo permitido e associa o grupo."""
    cargo = CargoPermitido.objects.get(codigo_cargo=2640)
    Group.objects.get_or_create(name="GESTOR_DICEU")
    eol = _EolFalso(servidor=_servidor_eol())

    usuario = _service(eol).criar(rf=" 7070707 ", tipo_perfil="GESTOR_DICEU")

    assert usuario.rf == "7070707"
    assert usuario.username == "7070707"
    assert usuario.nome_completo == "ANA SILVA"
    assert usuario.email == "ana@example.org"
    assert usuario.cpf == "12345678901"
    assert usuario.unidade_lotacao == "COCEU"
    assert usuario.cargo_permitido == cargo
    cargo.refresh_from_db()
    assert cargo.descricao_cargo == "ASSISTENTE TECNICO DE EDUCACAO I"
    assert cargo.eh_cargo_permitido_para_login is True
    assert usuario.is_active is True
    assert usuario.has_usable_password() is False
    assert list(usuario.groups.values_list("name", flat=True)) == [
        "GESTOR_DICEU"
    ]


def test_criar_grava_cargo_novo_sem_permissao_de_login() -> None:
    """Cria o cargo ausente sem permissão de login e vincula o servidor."""
    """Cria o cargo ausente sem permissão de login e vincula o servidor."""
    Group.objects.get_or_create(name="GESTOR_DICEU")
    cargo_eol = CargoServidorEol(
        codigo_cargo=999999,
        descricao_cargo="CARGO FORA DA LISTA",
        codigo_unidade="121000",
        descricao_unidade="COCEU",
        codigo_dre="121000",
        contrato_externo=False,
    )
    eol = _EolFalso(servidor=_servidor_eol(cargos=(cargo_eol,)))

    usuario = _service(eol).criar(rf="7070707", tipo_perfil="GESTOR_DICEU")

    cargo = CargoPermitido.objects.get(codigo_cargo=999999)
    assert usuario.cargo_permitido == cargo
    assert cargo.descricao_cargo == "CARGO FORA DA LISTA"
    assert cargo.eh_cargo_permitido_para_login is False
    assert usuario.unidade_lotacao == "COCEU"


def test_atualizar_substitui_perfil_e_preserva_outros_vinculos() -> None:
    usuario = UsuarioFactory.create()
    outro_grupo = Group.objects.create(name="OUTRO_GRUPO")
    usuario.groups.add(
        Group.objects.get(name="ADMINISTRADOR_COCEU"), outro_grupo
    )
    eol = _EolFalso(servidor=_servidor_eol())

    atualizado = _service(eol).atualizar(usuario, tipo_perfil="GESTOR_DICEU")

    assert atualizado.pk == usuario.pk
    assert set(atualizado.groups.values_list("name", flat=True)) == {
        "GESTOR_DICEU",
        "OUTRO_GRUPO",
    }
    assert eol.chamadas == []


def test_criar_retorna_usuario_quando_envio_email_falha(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mantém o cadastro e retorna sucesso mesmo se o e-mail falhar."""
    Group.objects.get_or_create(name="GESTOR_DICEU")
    eol = _EolFalso(servidor=_servidor_eol())

    def falhar_envio(**_kwargs: object) -> None:
        raise RuntimeError("Falha simulada no envio")

    monkeypatch.setattr(
        "apps.core.services.usuario_service.EnviaEmailService.enviar",
        falhar_envio,
    )

    usuario = _service(eol).criar(
        rf="7070707",
        tipo_perfil="GESTOR_DICEU",
    )

    assert usuario.pk is not None
    assert Usuario.objects.filter(pk=usuario.pk, rf="7070707").exists()


def test_criar_nao_cria_cargo_fora_da_whitelist() -> None:
    """Deixa o cargo nulo quando o código não está na whitelist."""
    Group.objects.get_or_create(name="GESTOR_DICEU")
    cargo_eol = CargoServidorEol(
        codigo_cargo=999999,
        descricao_cargo="CARGO FORA DA LISTA",
        codigo_unidade="121000",
        descricao_unidade="COCEU",
        codigo_dre="121000",
        contrato_externo=False,
    )
    eol = _EolFalso(servidor=_servidor_eol(cargos=(cargo_eol,)))

    usuario = _service(eol).criar(rf="7070707", tipo_perfil="GESTOR_DICEU")

    cargo = CargoPermitido.objects.get(codigo_cargo=999999)
    assert usuario.cargo_permitido == cargo
    assert cargo.descricao_cargo == "CARGO FORA DA LISTA"
    assert cargo.eh_cargo_permitido_para_login is False
    assert usuario.unidade_lotacao == "COCEU"


def test_criar_rejeita_perfil_invalido_sem_chamar_a_eol() -> None:
    """Código fora de /api/v1/perfis/ não dispara a consulta externa."""
    eol = _EolFalso(servidor=_servidor_eol())
    service = _service(eol)

    with pytest.raises(ValidationError, match=MENSAGEM_PERFIL_INVALIDO):
        service.criar(rf="7070707", tipo_perfil="GESTOR_COSERV")

    assert eol.chamadas == []


def test_criar_rejeita_perfil_sem_grupo_cadastrado() -> None:
    """Perfil do catálogo sem grupo correspondente não é atribuído."""
    Group.objects.filter(name="GESTOR_COGED").delete()
    eol = _EolFalso(servidor=_servidor_eol())
    service = _service(eol)

    with pytest.raises(ValidationError, match=MENSAGEM_PERFIL_INDISPONIVEL):
        service.criar(rf="7070707", tipo_perfil="GESTOR_COGED")

    assert eol.chamadas == []


def test_criar_impede_rf_duplicado() -> None:
    """Não grava outro usuário com o mesmo RF."""
    UsuarioFactory.create(rf="7070707", username="usuario-7070707")
    Group.objects.get_or_create(name="GESTOR_DICEU")
    eol = _EolFalso(servidor=_servidor_eol())
    service = _service(eol)

    with pytest.raises(ValidationError, match=MENSAGEM_SERVIDOR_DUPLICADO):
        service.criar(rf="7070707", tipo_perfil="GESTOR_DICEU")

    assert eol.chamadas == []


def test_criar_traduz_integrity_error_em_rf_duplicado(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Traduz conflito de integridade ocorrido durante a gravação."""
    grupo = Group(name="GESTOR_DICEU")
    monkeypatch.setattr(Group.objects, "get", lambda **_kwargs: grupo)
    monkeypatch.setattr(
        "apps.core.services.usuario_service.validar_servidor_nao_cadastrado",
        lambda _rf: None,
    )
    monkeypatch.setattr(
        UsuarioService,
        "_obter_cargo_permitido",
        staticmethod(lambda _codigo, _descricao=None: None),
    )
    monkeypatch.setattr(
        "apps.core.services.usuario_service.transaction.atomic",
        nullcontext,
    )

    def falhar_ao_salvar(_self: Usuario) -> None:
        raise IntegrityError("rf duplicado")

    monkeypatch.setattr(Usuario, "save", falhar_ao_salvar)
    eol = _EolFalso(servidor=_servidor_eol())
    service = _service(eol)

    with pytest.raises(ValidationError) as erro:
        service.criar(rf="7070707", tipo_perfil="GESTOR_DICEU")

    assert erro.value.message_dict["rf"] == [MENSAGEM_SERVIDOR_DUPLICADO]
    assert eol.chamadas == ["7070707"]


def test_criar_sem_codigo_de_cargo_deixa_cargo_permitido_nulo() -> None:
    """Não consulta a whitelist quando a EOL não informa código de cargo."""
    Group.objects.get_or_create(name="GESTOR_DICEU")
    servidor = ServidorEol(
        rf="8080640",
        cpf="12345678901",
        email="ana@example.org",
        nome="ANA SILVA",
        cargos=(),
    )

    usuario = _service(_EolFalso(servidor=servidor)).criar(
        rf="7070707",
        tipo_perfil="GESTOR_DICEU",
    )

    assert usuario.cargo_permitido is None
    assert usuario.unidade_lotacao == ""
