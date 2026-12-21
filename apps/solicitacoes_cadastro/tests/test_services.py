"""Testes dos casos de uso do domínio de solicitações."""

from datetime import datetime

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone

from apps.integracoes.eol.port import DadosUnidadeEol
from apps.solicitacoes_cadastro.constants import MENSAGEM_CPF_JA_EXISTE
from apps.solicitacoes_cadastro.models import SolicitacaoCadastroNaoServidor
from apps.solicitacoes_cadastro.services import SolicitacaoCadastroService

pytestmark = pytest.mark.django_db


def unidade(**alteracoes):
    dados = {
        "nome": "Unidade EOL",
        "codigo_eol": "501685",
        "sigla_tipo_escola": "MOVA",
        "nome_dre": "DRE EOL",
        "sigla_dre": "DRE - IQ",
        "codigo_dre": "108700",
        "email": "",
        "telefone": "",
        "cep": "08230-620",
        "tipo_logradouro": "Rua",
        "logradouro": "LAÇOS DE OURO",
        "bairro": "VILA VERDE",
        "numero": "400",
        "complemento": "",
        "municipio": "SAO PAULO",
        "uf": "SP",
    }
    dados.update(alteracoes)
    return DadosUnidadeEol(**dados)


def dados_criacao(cpf):
    return {
        "nome_completo": " Pessoa Teste ",
        "cpf": cpf,
        "email": " Pessoa@Example.com ",
        "dre_codigo": "108700",
        "unidade_codigo": "501685",
        "perfil_requerido": "USUARIO_UE",
    }


class PoloFake:
    def __init__(self, registro):
        """Guarda registro retornado e códigos consultados."""
        self.registro = registro
        self.codigos_consultados = []

    def obter_dados_unidade(self, codigo):
        self.codigos_consultados.append(codigo)
        return self.registro


def test_criar_consulta_eol_e_guarda_snapshot(cpf_valido):
    polo = PoloFake(unidade())
    solicitacao = SolicitacaoCadastroService(polo).criar(
        **dados_criacao(cpf_valido())
    )

    assert polo.codigos_consultados == ["501685"]
    assert solicitacao.nome_completo == "Pessoa Teste"
    assert solicitacao.email == "pessoa@example.com"
    assert solicitacao.dre_nome == "DRE EOL"
    assert solicitacao.unidade_nome == "Unidade EOL"
    assert solicitacao.unidade_sigla_tipo_escola == "MOVA"
    assert solicitacao.eh_servidor is False


@pytest.mark.parametrize(
    "alteracoes",
    [{"cpf": "123"}, {"perfil_requerido": "ADMINISTRADOR_COCEU"}],
)
def test_criar_rejeita_dados_locais_sem_consultar_eol(cpf_valido, alteracoes):
    polo = PoloFake(unidade())
    dados = dados_criacao(cpf_valido())
    dados.update(alteracoes)
    service = SolicitacaoCadastroService(polo)

    with pytest.raises(ValidationError):
        service.criar(**dados)

    assert polo.codigos_consultados == []


def test_criar_rejeita_cpf_ja_solicitado(cpf_valido, solicitacao_factory):
    cpf = cpf_valido()
    solicitacao_factory(cpf=cpf)
    polo = PoloFake(unidade())
    service = SolicitacaoCadastroService(polo)
    dados = dados_criacao(cpf)

    with pytest.raises(ValidationError) as erro:
        service.criar(**dados)

    assert MENSAGEM_CPF_JA_EXISTE in erro.value.messages
    assert polo.codigos_consultados == []


def test_criar_rejeita_unidade_de_outra_dre(cpf_valido):
    polo = PoloFake(unidade(codigo_dre="999999"))
    service = SolicitacaoCadastroService(polo)
    dados = dados_criacao(cpf_valido())

    with pytest.raises(ValidationError):
        service.criar(**dados)


def test_criar_converte_integrity_error_de_cpf_duplicado(
    cpf_valido, monkeypatch
):
    from apps.solicitacoes_cadastro.services import (
        solicitacao_cadastro_service as modulo,
    )

    cpf = cpf_valido()
    SolicitacaoCadastroNaoServidor.objects.create(
        nome_completo="Existente",
        cpf=cpf,
        email="existente@example.com",
        dre_codigo="108700",
        dre_nome="DRE",
        unidade_codigo="501685",
        unidade_nome="Unidade",
        perfil_requerido="USUARIO_UE",
    )
    monkeypatch.setattr(modulo, "validar_cpf_disponivel", lambda *_a: None)
    original_create = SolicitacaoCadastroNaoServidor.objects.create

    def criar_com_colisao(**kwargs):
        if kwargs.get("cpf") == cpf:
            raise IntegrityError("unique")
        return original_create(**kwargs)

    monkeypatch.setattr(
        SolicitacaoCadastroNaoServidor.objects, "create", criar_com_colisao
    )

    service = SolicitacaoCadastroService(PoloFake(unidade()))
    dados = dados_criacao(cpf)

    with pytest.raises(ValidationError) as erro:
        service.criar(**dados)

    assert MENSAGEM_CPF_JA_EXISTE in erro.value.messages


def test_criar_propaga_integrity_error_sem_cpf_duplicado(
    cpf_valido, monkeypatch
):
    from apps.solicitacoes_cadastro.services import (
        solicitacao_cadastro_service as modulo,
    )

    monkeypatch.setattr(modulo, "validar_cpf_disponivel", lambda *_a: None)
    monkeypatch.setattr(
        SolicitacaoCadastroNaoServidor.objects,
        "create",
        lambda **_kwargs: (_ for _ in ()).throw(IntegrityError("outra")),
    )

    service = SolicitacaoCadastroService(PoloFake(unidade()))
    dados = dados_criacao(cpf_valido())

    with pytest.raises(IntegrityError):
        service.criar(**dados)


def test_listar_retorna_todas_as_solicitacoes(solicitacao_factory):
    solicitacao = solicitacao_factory()

    assert list(SolicitacaoCadastroService.listar()) == [solicitacao]


def test_listar_aplica_filtros_de_nome_status_dre_unidade_e_data(
    solicitacao_factory,
):
    solicitacao = solicitacao_factory(
        nome_completo="Ana Pessoa",
        status="pendente_analise",
        dre_codigo="108700",
        unidade_codigo="501685",
    )
    outra = solicitacao_factory(
        nome_completo="Outra Pessoa",
        status="pendente_analise",
        dre_codigo="108900",
        unidade_codigo="093971",
    )
    SolicitacaoCadastroNaoServidor.objects.filter(pk=solicitacao.pk).update(
        criado_em=datetime(
            2026, 12, 20, 12, tzinfo=timezone.get_current_timezone()
        )
    )
    SolicitacaoCadastroNaoServidor.objects.filter(pk=outra.pk).update(
        criado_em=datetime(
            2026, 12, 19, 12, tzinfo=timezone.get_current_timezone()
        ),
        status="reprovada",
    )

    resultado = SolicitacaoCadastroService.listar(
        nome="  ana  ",
        status="pendente_analise",
        dre_codigo="108700",
        unidade_codigo="501685",
        data_solicitacao="2026-12-20",
    )

    assert list(resultado) == [solicitacao]


def test_atualizar_altera_somente_perfil(solicitacao_factory):
    solicitacao = solicitacao_factory(nome_completo="Original")

    atualizada = SolicitacaoCadastroService().atualizar(
        solicitacao, perfil_requerido="GESTOR_POLO"
    )

    atualizada.refresh_from_db()
    assert atualizada.perfil_requerido == "GESTOR_POLO"
    assert atualizada.nome_completo == "Original"
