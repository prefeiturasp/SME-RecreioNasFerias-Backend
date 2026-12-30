"""Testes unitarios do client EOL."""

from __future__ import annotations

from typing import Any

import pytest
import requests

from apps.integracoes.eol.client import EolClient
from apps.integracoes.eol.exceptions import (
    EolConfigError,
    EolContratoError,
    EolIndisponivelError,
)

TEST_EOL = "094633"
TEST_CARGO = 3360
TEST_CODIGO_ALUNO = "1000001"
TEST_CODIGO_TURMA = 3026805
TEST_CPF_RESPONSAVEL = "12345678909"
TEST_RF_SERVIDOR = "8080640"


class FakeResponse:
    """Response minima para testes do client."""

    def __init__(
        self,
        *,
        status_code: int,
        data: object | None = None,
        text: str = "",
        content: bytes = b"",
    ) -> None:
        """Inicializa a resposta fake com status, payload e corpo bruto."""
        self.status_code = status_code
        self._data = data
        self.text = text
        self.content = content

    def json(self) -> object:
        """Retorna o payload fake ou simula JSON invalido."""
        if isinstance(self._data, Exception):
            raise self._data
        return self._data


class FakeSession:
    """Sessao HTTP fake para inspeção do request emitido."""

    def __init__(self, response: FakeResponse | Exception) -> None:
        """Inicializa a sessão fake com a resposta a ser devolvida."""
        self.response = response
        self.request_args: dict[str, object] | None = None

    def request(self, method: str, url: str, **kwargs: object) -> FakeResponse:
        """Registra a chamada e retorna a resposta programada."""
        self.request_args = {
            "method": method,
            "url": url,
            **kwargs,
        }
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def _configurar_ambiente(settings: Any) -> None:
    """Define a configuração mínima da integração para os testes."""
    settings.AUTH_API_BASE_URL = "https://eol.exemplo.gov.br"
    settings.AUTH_API_EOL_KEY = "api-key"
    settings.AUTH_API_CONNECT_TIMEOUT_SECONDS = 5
    settings.AUTH_API_TIMEOUT_SECONDS = 60


def test_listar_tipos_escola_envia_requisicao_esperada(
    settings: Any,
) -> None:
    """Garante o request esperado para o catálogo de tipos de escola."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data=[{"codigo": 1, "descricaoSigla": "EMEF"}],
    )
    session = FakeSession(response)

    dados = EolClient(session=session).listar_tipos_escola()

    assert dados == [{"codigo": 1, "descricaoSigla": "EMEF"}]
    assert session.request_args == {
        "method": "GET",
        "url": "https://eol.exemplo.gov.br/api/escolas/tiposEscolas",
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_listar_tipos_escola_rejeita_resposta_invalida(settings: Any) -> None:
    """Rejeita catálogo de tipos de escola fora do formato de lista."""
    _configurar_ambiente(settings)
    client = EolClient(
        session=FakeSession(FakeResponse(status_code=200, data={}))
    )

    with pytest.raises(EolContratoError):
        client.listar_tipos_escola()


def test_listar_dres_envia_requisicao_esperada(settings: Any) -> None:
    """Garante o request esperado para o catálogo de DREs."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data=[
            {
                "codigoDRE": "108100",
                "nomeDRE": "DRE Butantã",
                "siglaDRE": "DRE - BT",
            }
        ],
    )
    session = FakeSession(response)

    dados = EolClient(session=session).listar_dres()

    assert dados == [
        {
            "codigoDRE": "108100",
            "nomeDRE": "DRE Butantã",
            "siglaDRE": "DRE - BT",
        }
    ]
    assert session.request_args == {
        "method": "GET",
        "url": "https://eol.exemplo.gov.br/api/DREs",
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_listar_dres_rejeita_resposta_invalida(settings: Any) -> None:
    """Rejeita catálogo de DREs fora do formato de lista."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=200, data={})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.listar_dres()


def test_listar_todas_unidades_envia_requisicao_esperada(
    settings: Any,
) -> None:
    """Garante o request HTTP esperado do catalogo de unidades."""
    _configurar_ambiente(settings)

    response = FakeResponse(
        status_code=200,
        data=[{"codigoEscola": TEST_EOL, "nomeEscola": "EMEF Teste"}],
    )
    session = FakeSession(response)

    dados = EolClient(session=session).listar_todas_unidades()

    assert dados == [{"codigoEscola": TEST_EOL, "nomeEscola": "EMEF Teste"}]
    assert session.request_args == {
        "method": "GET",
        "url": "https://eol.exemplo.gov.br/api/escolas/todas-unidades",
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_listar_todas_unidades_ignora_itens_nao_dicionarios(
    settings: Any,
) -> None:
    """Filtra itens invalidos do catalogo bruto de unidades."""
    _configurar_ambiente(settings)

    response = FakeResponse(
        status_code=200,
        data=[
            {"codigoEscola": TEST_EOL},
            "item-invalido",
            {"codigoEscola": "121000"},
        ],
    )

    dados = EolClient(session=FakeSession(response)).listar_todas_unidades()

    assert dados == [{"codigoEscola": TEST_EOL}, {"codigoEscola": "121000"}]


def test_listar_unidades_por_dre_envia_requisicao_esperada(
    settings: Any,
) -> None:
    """Consulta o catálogo rápido por DRE e filtra itens inválidos."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data=[
            {
                "codigoUe": "000256",
                "nomeUe": "Wilma Alvarenga de Oliveira",
                "codigoIntegracao": "162200000650000",
            },
            "item-invalido",
        ],
    )
    session = FakeSession(response)

    dados = EolClient(session=session).listar_unidades_por_dre(" 108200 ")

    assert dados == [
        {
            "codigoUe": "000256",
            "nomeUe": "Wilma Alvarenga de Oliveira",
            "codigoIntegracao": "162200000650000",
        }
    ]
    assert session.request_args == {
        "method": "GET",
        "url": (
            "https://eol.exemplo.gov.br/api/DREs/108200/"
            "unidades/codigo-integracao"
        ),
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_listar_unidades_por_dre_rejeita_resposta_que_nao_seja_lista(
    settings: Any,
) -> None:
    """Rejeita resposta do catálogo da DRE fora do formato de lista."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=200, data={"unidades": []})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.listar_unidades_por_dre("108200")


def test_listar_unidades_por_dre_rejeita_falha_http(settings: Any) -> None:
    """Traduz falhas HTTP do catálogo por DRE para indisponibilidade."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=503,
        data={"detail": "catálogo indisponível"},
    )
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolIndisponivelError, match="catálogo indisponível"):
        client.listar_unidades_por_dre("108200")


def test_obter_dados_unidade_retorna_payload_bruto(settings: Any) -> None:
    """Devolve o payload bruto de dados detalhados da unidade."""
    _configurar_ambiente(settings)

    response = FakeResponse(status_code=200, data={"nome": "EMEF Teste"})
    session = FakeSession(response)

    dados = EolClient(session=session).obter_dados_unidade(TEST_EOL)

    assert dados == {"nome": "EMEF Teste"}
    assert session.request_args == {
        "method": "GET",
        "url": f"https://eol.exemplo.gov.br/api/escolas/dados/{TEST_EOL}",
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_obter_dados_unidade_retorna_none_para_404(settings: Any) -> None:
    """Trata unidade nao encontrada como ausencia de dados."""
    _configurar_ambiente(settings)

    response = FakeResponse(status_code=404, data={})

    dados = EolClient(session=FakeSession(response)).obter_dados_unidade(
        TEST_EOL
    )

    assert dados is None


def test_obter_cargos_envia_requisicao_esperada(settings: Any) -> None:
    """Consulta o catálogo bruto de cargos da EOL."""
    _configurar_ambiente(settings)
    payload = [{"codigoCargo": TEST_CARGO, "nomeCargo": "Professor"}]
    session = FakeSession(FakeResponse(status_code=200, data=payload))

    dados = EolClient(session=session).obter_cargos()

    assert dados == payload
    assert session.request_args == {
        "method": "GET",
        "url": "https://eol.exemplo.gov.br/api/cargos",
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_obter_cargos_rejeita_404(settings: Any) -> None:
    """Trata HTTP 404 como indisponibilidade da integração."""
    _configurar_ambiente(settings)
    session = FakeSession(FakeResponse(status_code=404, data={}))
    client = EolClient(session=session)

    with pytest.raises(EolIndisponivelError) as erro:
        client.obter_cargos()

    assert erro.value.status_code == 404


def test_obter_cargos_rejeita_resposta_que_nao_seja_lista(
    settings: Any,
) -> None:
    """Rejeita respostas da EOL fora do contrato de lista JSON."""
    _configurar_ambiente(settings)
    session = FakeSession(FakeResponse(status_code=200, data={}))
    client = EolClient(session=session)

    with pytest.raises(EolContratoError):
        client.obter_cargos()


def test_obter_cargos_ignora_itens_que_nao_sejam_objetos(
    settings: Any,
) -> None:
    """Ignora itens que não sejam objetos JSON."""
    _configurar_ambiente(settings)
    cargo = {"codigoCargo": TEST_CARGO, "nomeCargo": "Professor"}
    session = FakeSession(FakeResponse(status_code=200, data=[None, cargo]))

    dados = EolClient(session=session).obter_cargos()

    assert dados == [cargo]


def test_obter_funcionarios_por_cargo_retorna_lista(settings: Any) -> None:
    """Devolve a lista bruta de funcionarios no cargo informado."""
    _configurar_ambiente(settings)

    response = FakeResponse(
        status_code=200,
        data=[{"nomeServidor": "Diretor Teste"}],
        content=b"[{}]",
    )
    session = FakeSession(response)

    funcionarios = EolClient(session=session).obter_funcionarios_por_cargo(
        TEST_EOL, TEST_CARGO
    )

    assert funcionarios == [{"nomeServidor": "Diretor Teste"}]
    assert session.request_args == {
        "method": "GET",
        "url": (
            f"https://eol.exemplo.gov.br/api/escolas/{TEST_EOL}/"
            f"funcionarios/cargos/{TEST_CARGO}"
        ),
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_obter_funcionarios_por_cargo_retorna_vazio_para_404(
    settings: Any,
) -> None:
    """Trata unidade sem funcionarios no cargo como lista vazia."""
    _configurar_ambiente(settings)

    response = FakeResponse(status_code=404, data={})

    funcionarios = EolClient(
        session=FakeSession(response)
    ).obter_funcionarios_por_cargo(TEST_EOL, TEST_CARGO)

    assert funcionarios == []


def test_client_falha_sem_configuracao(settings: Any) -> None:
    """Impede a consulta sem URL e chave configuradas."""
    settings.AUTH_API_BASE_URL = ""
    settings.AUTH_API_EOL_KEY = ""
    response = FakeResponse(status_code=200, data=[])
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolConfigError):
        client.listar_todas_unidades()


def test_client_falha_sem_chave_eol(settings: Any) -> None:
    """Impede consulta quando somente a chave EOL está ausente."""
    _configurar_ambiente(settings)
    settings.AUTH_API_EOL_KEY = ""
    response = FakeResponse(status_code=200, data=[])
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolConfigError):
        client.listar_dres()


def test_client_mapeia_erro_de_rede_para_indisponibilidade(
    settings: Any,
) -> None:
    """Converte erros de rede em indisponibilidade da integração."""
    _configurar_ambiente(settings)
    client = EolClient(
        session=FakeSession(requests.RequestException("falha de rede"))
    )

    with pytest.raises(EolIndisponivelError):
        client.listar_todas_unidades()


def test_client_mapeia_5xx_para_indisponibilidade(settings: Any) -> None:
    """Converte erro HTTP 5xx em indisponibilidade da integração."""
    _configurar_ambiente(settings)

    response = FakeResponse(status_code=503, data={"detail": "indisponivel"})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolIndisponivelError, match="indisponivel"):
        client.listar_todas_unidades()


def test_client_rejeita_json_invalido(settings: Any) -> None:
    """Rejeita resposta 200 sem JSON valido."""
    _configurar_ambiente(settings)

    response = FakeResponse(status_code=200, data=ValueError("json invalido"))
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.listar_todas_unidades()


def test_client_rejeita_lista_inesperada_em_unidades(settings: Any) -> None:
    """Rejeita resposta de unidades que nao seja uma lista."""
    _configurar_ambiente(settings)

    response = FakeResponse(status_code=200, data={"unidades": []})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.listar_todas_unidades()


def test_client_rejeita_dados_inesperados_na_unidade(settings: Any) -> None:
    """Rejeita resposta de dados da unidade que nao seja um dicionario."""
    _configurar_ambiente(settings)

    response = FakeResponse(status_code=200, data=[{"nome": "EMEF"}])
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.obter_dados_unidade(TEST_EOL)


def test_client_rejeita_dados_inesperados_no_cargo(settings: Any) -> None:
    """Rejeita resposta de funcionários que não seja uma lista."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=200, data={}, content=b"{}")
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.obter_funcionarios_por_cargo(TEST_EOL, TEST_CARGO)


def test_client_retorna_vazio_para_corpo_sem_conteudo(settings: Any) -> None:
    """Trata resposta sem corpo como ausência de funcionários."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=200, content=b"")

    funcionarios = EolClient(
        session=FakeSession(response)
    ).obter_funcionarios_por_cargo(TEST_EOL, TEST_CARGO)

    assert funcionarios == []


def test_client_extrai_texto_de_erro_nao_json(settings: Any) -> None:
    """Usa o texto da resposta quando o erro HTTP não contém JSON."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=500, data=ValueError(), text=" falha ")
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolIndisponivelError, match="falha"):
        client.listar_dres()


def test_client_usa_mensagem_generica_para_erro_sem_campo_conhecido(
    settings: Any,
) -> None:
    """Usa contexto quando o JSON de erro não possui mensagem conhecida."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=500, data={"codigo": 500})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolIndisponivelError, match="listar DREs"):
        client.listar_dres()


def test_client_extrai_mensagem_de_campo_generico_de_erro(
    settings: Any,
) -> None:
    """Extrai texto de um campo não padronizado da resposta de erro."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=500, data={"codigo": "falha"})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolIndisponivelError, match="falha"):
        client.listar_dres()


def test_client_extrai_mensagem_quando_erro_e_texto_json(
    settings: Any,
) -> None:
    """Usa o texto quando a SME devolve o erro como string JSON."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=601,
        data="Os códigos dos Alunos são obrigatórios.",
    )
    client = EolClient(session=FakeSession(response))

    with pytest.raises(
        EolIndisponivelError,
        match="Os códigos dos Alunos são obrigatórios.",
    ):
        client.listar_alunos(TEST_CODIGO_ALUNO)


def test_listar_alunos_envia_requisicao_esperada(settings: Any) -> None:
    """Garante o request esperado da consulta de aluno pelo código EOL."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data=[
            {
                "codigoAluno": int(TEST_CODIGO_ALUNO),
                "nomeAluno": "Aluna de Teste",
            }
        ],
    )
    session = FakeSession(response)

    dados = EolClient(session=session).listar_alunos(TEST_CODIGO_ALUNO)

    assert dados == [
        {
            "codigoAluno": int(TEST_CODIGO_ALUNO),
            "nomeAluno": "Aluna de Teste",
        }
    ]
    assert session.request_args == {
        "method": "GET",
        "url": (
            "https://eol.exemplo.gov.br/api/alunos/alunos"
            f"?codigosAluno={TEST_CODIGO_ALUNO}"
        ),
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_listar_alunos_devolve_lista_vazia(settings: Any) -> None:
    """Lista vazia significa código não encontrado, sem erro de contrato."""
    _configurar_ambiente(settings)

    dados = EolClient(
        session=FakeSession(FakeResponse(status_code=200, data=[]))
    ).listar_alunos("000")

    assert dados == []


def test_obter_informacoes_aluno_retorna_none_para_404(
    settings: Any,
) -> None:
    """Trata aluno nao encontrado como ausencia de dados."""
    _configurar_ambiente(settings)

    response = FakeResponse(status_code=404, data={})

    dados = EolClient(session=FakeSession(response)).obter_informacoes_aluno(
        TEST_CODIGO_ALUNO
    )

    assert dados is None


def test_listar_alunos_rejeita_resposta_invalida(settings: Any) -> None:
    """Rejeita consulta de aluno cujo corpo não é uma lista."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=200, data={})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.listar_alunos(TEST_CODIGO_ALUNO)


def test_listar_alunos_ignora_itens_nao_dicionarios(settings: Any) -> None:
    """Filtra itens que não são objeto na lista de alunos."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data=[{"codigoAluno": int(TEST_CODIGO_ALUNO)}, "item-invalido"],
    )

    dados = EolClient(session=FakeSession(response)).listar_alunos(
        TEST_CODIGO_ALUNO
    )

    assert dados == [{"codigoAluno": int(TEST_CODIGO_ALUNO)}]


def test_listar_alunos_falha_sem_configuracao(settings: Any) -> None:
    """Impede a consulta de aluno sem URL e chave configuradas."""
    settings.AUTH_API_BASE_URL = ""
    settings.AUTH_API_EOL_KEY = ""
    response = FakeResponse(status_code=200, data=[])
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolConfigError):
        client.listar_alunos(TEST_CODIGO_ALUNO)


def test_listar_alunos_mapeia_erro_de_rede(settings: Any) -> None:
    """Converte falha de rede da consulta de aluno em indisponibilidade."""
    _configurar_ambiente(settings)
    erro_rede = requests.RequestException("falha de rede")
    client = EolClient(session=FakeSession(erro_rede))

    with pytest.raises(EolIndisponivelError):
        client.listar_alunos(TEST_CODIGO_ALUNO)


def test_obter_informacoes_aluno_retorna_payload_bruto(
    settings: Any,
) -> None:
    """Devolve a ficha bruta e a URL do aluno."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=200, data={"nomeMae": "Maria Mae"})
    session = FakeSession(response)

    dados = EolClient(session=session).obter_informacoes_aluno(
        TEST_CODIGO_ALUNO
    )

    assert dados == {"nomeMae": "Maria Mae"}
    assert session.request_args == {
        "method": "GET",
        "url": (
            "https://eol.exemplo.gov.br/api/alunos/"
            f"{TEST_CODIGO_ALUNO}/informacoes"
        ),
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_obter_informacoes_aluno_rejeita_resposta_invalida(
    settings: Any,
) -> None:
    """Rejeita ficha cujo corpo não é um objeto."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data=[{"nomeMae": "Maria"}],
    )
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.obter_informacoes_aluno(TEST_CODIGO_ALUNO)


def test_obter_informacoes_aluno_mapeia_erro_de_rede(
    settings: Any,
) -> None:
    """Converte falha de rede da ficha em indisponibilidade."""
    _configurar_ambiente(settings)
    erro_rede = requests.RequestException("falha de rede")
    client = EolClient(session=FakeSession(erro_rede))

    with pytest.raises(EolIndisponivelError):
        client.obter_informacoes_aluno(TEST_CODIGO_ALUNO)


def test_listar_alunos_por_cpf_responsavel_envia_requisicao_esperada(
    settings: Any,
) -> None:
    """Garante o request esperado da consulta pelo CPF do responsável."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data=[{"codigoAluno": int(TEST_CODIGO_ALUNO)}],
    )
    session = FakeSession(response)

    dados = EolClient(session=session).listar_alunos_por_cpf_responsavel(
        "123.456.789-09"
    )

    assert dados == [{"codigoAluno": int(TEST_CODIGO_ALUNO)}]
    assert session.request_args == {
        "method": "GET",
        "url": (
            "https://eol.exemplo.gov.br/api/alunos/responsaveis/"
            f"{TEST_CPF_RESPONSAVEL}"
        ),
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_listar_alunos_por_cpf_responsavel_devolve_lista_vazia(
    settings: Any,
) -> None:
    """Lista vazia significa CPF não encontrado, sem erro de contrato."""
    _configurar_ambiente(settings)

    dados = EolClient(
        session=FakeSession(FakeResponse(status_code=200, data=[]))
    ).listar_alunos_por_cpf_responsavel(TEST_CPF_RESPONSAVEL)

    assert dados == []


def test_listar_alunos_por_cpf_responsavel_trata_404_como_lista_vazia(
    settings: Any,
) -> None:
    """HTTP 404 do responsável também significa CPF não encontrado."""
    _configurar_ambiente(settings)

    dados = EolClient(
        session=FakeSession(FakeResponse(status_code=404, data={}))
    ).listar_alunos_por_cpf_responsavel(TEST_CPF_RESPONSAVEL)

    assert dados == []


def test_listar_alunos_por_cpf_responsavel_rejeita_resposta_invalida(
    settings: Any,
) -> None:
    """Rejeita consulta de responsável cujo corpo não é uma lista."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=200, data={})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.listar_alunos_por_cpf_responsavel(TEST_CPF_RESPONSAVEL)


def test_listar_alunos_por_cpf_responsavel_ignora_itens_nao_dicionarios(
    settings: Any,
) -> None:
    """Filtra itens que não são objeto na lista do responsável."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data=[{"codigoAluno": int(TEST_CODIGO_ALUNO)}, "item-invalido"],
    )

    client = EolClient(session=FakeSession(response))

    dados = client.listar_alunos_por_cpf_responsavel(TEST_CPF_RESPONSAVEL)

    assert dados == [{"codigoAluno": int(TEST_CODIGO_ALUNO)}]


def test_listar_alunos_por_cpf_responsavel_falha_sem_configuracao(
    settings: Any,
) -> None:
    """Impede a consulta por CPF sem URL e chave configuradas."""
    settings.AUTH_API_BASE_URL = ""
    settings.AUTH_API_EOL_KEY = ""
    response = FakeResponse(status_code=200, data=[])
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolConfigError):
        client.listar_alunos_por_cpf_responsavel(TEST_CPF_RESPONSAVEL)


def test_listar_alunos_por_cpf_responsavel_mapeia_erro_de_rede(
    settings: Any,
) -> None:
    """Converte falha de rede da consulta por CPF em indisponibilidade."""
    _configurar_ambiente(settings)
    erro_rede = requests.RequestException("falha de rede")
    client = EolClient(session=FakeSession(erro_rede))

    with pytest.raises(EolIndisponivelError):
        client.listar_alunos_por_cpf_responsavel(TEST_CPF_RESPONSAVEL)


def test_obter_dados_turma_envia_requisicao_esperada(settings: Any) -> None:
    """Devolve o payload bruto e a URL da turma."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data={"codigo": TEST_CODIGO_TURMA, "nomeTurma": "7C", "ano": "7"},
    )
    session = FakeSession(response)

    dados = EolClient(session=session).obter_dados_turma(TEST_CODIGO_TURMA)

    assert dados == {
        "codigo": TEST_CODIGO_TURMA,
        "nomeTurma": "7C",
        "ano": "7",
    }
    assert session.request_args == {
        "method": "GET",
        "url": (
            "https://eol.exemplo.gov.br/api/turmas/"
            f"{TEST_CODIGO_TURMA}/dados"
        ),
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


def test_obter_dados_turma_retorna_none_para_404(settings: Any) -> None:
    """Trata turma não encontrada como ausência de dados."""
    _configurar_ambiente(settings)

    dados = EolClient(
        session=FakeSession(FakeResponse(status_code=404, data={}))
    ).obter_dados_turma(TEST_CODIGO_TURMA)

    assert dados is None


def test_obter_dados_turma_rejeita_resposta_invalida(settings: Any) -> None:
    """Rejeita dados da turma cujo corpo não é um objeto."""
    _configurar_ambiente(settings)
    response = FakeResponse(
        status_code=200,
        data=[{"nomeTurma": "7C"}],
    )
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolContratoError):
        client.obter_dados_turma(TEST_CODIGO_TURMA)


def _servidor_bruto() -> dict[str, Any]:
    """Monta o payload de exemplo da consulta por registro funcional."""
    return {
        "rf": TEST_RF_SERVIDOR,
        "cpf": "22712612876",
        "email": "vania.montefusco@sme.prefeitura.sp.gov.br",
        "cargos": [
            {
                "codigoCargo": 2640,
                "descricaoCargo": "ASSISTENTE TECNICO DE EDUCACAO I",
                "codigoUnidade": "121000",
                "descricaoUnidade": (
                    "COORDENADORIA DOS CENTROS EDUCACIONAIS "
                    "UNIFICADOS - COCEU"
                ),
                "codigoDre": "121000",
                "contratoExterno": False,
            }
        ],
        "nome": "VANIA FERREIRA DA SILVA CANEKI",
        "inexistenteEol": False,
    }


def test_obter_dados_servidor_envia_requisicao_esperada(
    settings: Any,
) -> None:
    """Devolve o payload bruto e a URL do servidor pelo RF."""
    _configurar_ambiente(settings)
    payload = _servidor_bruto()
    session = FakeSession(
        FakeResponse(status_code=200, data=payload, content=b"{}")
    )

    dados = EolClient(session=session).obter_dados_servidor(
        f"  {TEST_RF_SERVIDOR}  "
    )

    assert dados == payload
    assert session.request_args == {
        "method": "GET",
        "url": (
            "https://eol.exemplo.gov.br/api/funcionarios/DadosSigpae/"
            f"{TEST_RF_SERVIDOR}"
        ),
        "headers": {"x-api-eol-key": "api-key"},
        "timeout": (5, 60),
    }


@pytest.mark.parametrize("status_code", [204, 404, 601])
def test_obter_dados_servidor_retorna_none_para_ausencia(
    settings: Any,
    status_code: int,
) -> None:
    """Trata HTTP 204, 404 e 601 como servidor não encontrado."""
    _configurar_ambiente(settings)

    dados = EolClient(
        session=FakeSession(FakeResponse(status_code=status_code, data={}))
    ).obter_dados_servidor(TEST_RF_SERVIDOR)

    assert dados is None


def test_obter_dados_servidor_retorna_none_para_corpo_vazio(
    settings: Any,
) -> None:
    """Trata resposta sem corpo como servidor não encontrado."""
    _configurar_ambiente(settings)

    dados = EolClient(
        session=FakeSession(FakeResponse(status_code=200, content=b""))
    ).obter_dados_servidor(TEST_RF_SERVIDOR)

    assert dados is None


def test_obter_dados_servidor_rejeita_resposta_invalida(
    settings: Any,
) -> None:
    """Rejeita dados do servidor cujo corpo não é um objeto."""
    _configurar_ambiente(settings)

    client = EolClient(
        session=FakeSession(
            FakeResponse(
                status_code=200,
                data=[{"rf": TEST_RF_SERVIDOR}],
                content=b"[]",
            )
        )
    )

    with pytest.raises(EolContratoError):
        client.obter_dados_servidor(TEST_RF_SERVIDOR)


def test_obter_dados_servidor_rejeita_json_invalido(settings: Any) -> None:
    """Rejeita resposta 200 sem JSON válido."""
    _configurar_ambiente(settings)

    client = EolClient(
        session=FakeSession(
            FakeResponse(
                status_code=200,
                data=ValueError("json invalido"),
                content=b"nao-json",
            )
        )
    )

    with pytest.raises(EolContratoError):
        client.obter_dados_servidor(TEST_RF_SERVIDOR)


def test_obter_dados_servidor_falha_sem_configuracao(settings: Any) -> None:
    """Impede a consulta do servidor sem URL e chave configuradas."""
    settings.AUTH_API_BASE_URL = ""
    settings.AUTH_API_EOL_KEY = ""
    response = FakeResponse(status_code=200, data={})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolConfigError):
        client.obter_dados_servidor(TEST_RF_SERVIDOR)


def test_obter_dados_servidor_mapeia_erro_de_rede(settings: Any) -> None:
    """Converte falha de rede da consulta do servidor em indisponibilidade."""
    _configurar_ambiente(settings)
    erro_rede = requests.RequestException("falha de rede")
    client = EolClient(session=FakeSession(erro_rede))

    with pytest.raises(EolIndisponivelError):
        client.obter_dados_servidor(TEST_RF_SERVIDOR)


def test_obter_dados_servidor_mapeia_5xx_para_indisponibilidade(
    settings: Any,
) -> None:
    """Converte erro HTTP 5xx da consulta do servidor em indisponibilidade."""
    _configurar_ambiente(settings)
    response = FakeResponse(status_code=503, data={"detail": "indisponivel"})
    client = EolClient(session=FakeSession(response))

    with pytest.raises(EolIndisponivelError, match="indisponivel"):
        client.obter_dados_servidor(TEST_RF_SERVIDOR)
