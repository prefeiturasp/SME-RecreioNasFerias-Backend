"""Testes unitarios do adaptador EOL."""

from __future__ import annotations

from typing import Any

import pytest

from apps.integracoes.eol.adapter import EolAdapter
from apps.integracoes.eol.client import EolClient
from apps.integracoes.eol.constants import CODIGO_CARGO_DIRETOR_ESCOLA
from apps.integracoes.eol.exceptions import (
    ConsultaServidorIndisponivelError,
    EolConfigError,
    EolContratoError,
    EolError,
    EolIndisponivelError,
    ServidorNaoEncontradoError,
)
from apps.integracoes.eol.port import (
    AlunoEol,
    CargoServidorEol,
    DadosUnidadeEol,
    DreEol,
    InformacoesAlunoEol,
    ParticipanteRedeEol,
    ServidorEol,
    TipoEscolaEol,
    UnidadeEol,
    UnidadeRecreioEol,
)
from apps.integracoes.eol.tests.test_client import FakeResponse, FakeSession


class FakeClient:
    """Client fake que simula os endpoints de escolas e de alunos."""

    def __init__(
        self,
        *,
        unidades: list[dict[str, Any]] | None = None,
        unidades_por_dre: list[dict[str, Any]] | None = None,
        tipos_escola: list[dict[str, Any]] | None = None,
        dres: list[dict[str, Any]] | None = None,
        dados: dict[str, dict[str, Any]] | None = None,
        diretores: dict[str, str] | None = None,
        falhas_dados: set[str] | None = None,
        falhas_diretores: set[str] | None = None,
        alunos: list[dict[str, Any]] | None = None,
        alunos_por_cpf: list[dict[str, Any]] | None = None,
        informacoes: dict[str, Any] | None = None,
        turmas: dict[int, dict[str, Any]] | None = None,
        servidor: dict[str, Any] | None = None,
        falha_servidor: EolError | None = None,
        cargos: list[dict[str, Any]] | None = None,
    ) -> None:
        """Inicializa o fake com os payloads que serão devolvidos."""
        self.unidades = unidades or []
        self.unidades_por_dre = unidades_por_dre or []
        self.tipos_escola = tipos_escola or []
        self.dres = dres or []
        self.dados = dados or {}
        self.diretores = diretores or {}
        self.falhas_dados = falhas_dados or set()
        self.falhas_diretores = falhas_diretores or set()
        self.alunos = alunos or []
        self.alunos_por_cpf = alunos_por_cpf or []
        self.informacoes = informacoes
        self.turmas = turmas or {}
        self.servidor = servidor
        self.falha_servidor = falha_servidor
        self.cargos = cargos
        self.calls_obter_dados: list[str] = []
        self.calls_unidades_por_dre: list[str] = []
        self.calls_obter_diretor: list[tuple[str, int]] = []
        self.calls_alunos_por_cpf: list[str] = []
        self.calls_informacoes: list[str] = []
        self.calls_turma: list[int] = []
        self.calls_servidor: list[str] = []

    def listar_todas_unidades(self) -> list[dict[str, Any]]:
        """Devolve o catalogo bruto configurado."""
        return self.unidades

    def listar_unidades_por_dre(
        self,
        codigo_dre: str,
    ) -> list[dict[str, Any]]:
        """Devolve o catálogo rápido da DRE configurado."""
        self.calls_unidades_por_dre.append(codigo_dre)
        return self.unidades_por_dre

    def listar_tipos_escola(self) -> list[dict[str, Any]]:
        """Devolve os tipos de escola configurados."""
        return self.tipos_escola

    def listar_dres(self) -> list[dict[str, Any]]:
        """Devolve as DREs configuradas."""
        return self.dres

    def obter_dados_unidade(self, codigo_eol: str) -> dict[str, Any] | None:
        """Devolve os dados brutos ou simula indisponibilidade pontual."""
        self.calls_obter_dados.append(codigo_eol)
        if codigo_eol in self.falhas_dados:
            raise EolIndisponivelError()
        return self.dados.get(codigo_eol)

    def obter_funcionarios_por_cargo(
        self,
        codigo_eol: str,
        codigo_cargo: int,
    ) -> list[dict[str, Any]]:
        """Devolve o diretor configurado para a unidade."""
        self.calls_obter_diretor.append((codigo_eol, codigo_cargo))
        if codigo_eol in self.falhas_diretores:
            raise EolIndisponivelError()
        nome = self.diretores.get(codigo_eol)
        if not nome:
            return []
        return [{"nomeServidor": nome}]

    def listar_alunos(self, codigo_eol: str) -> list[dict[str, Any]]:
        """Devolve a lista bruta de alunos configurada."""
        return self.alunos

    def listar_alunos_por_cpf_responsavel(
        self,
        cpf: str,
    ) -> list[dict[str, Any]]:
        """Devolve a lista bruta configurada para o CPF do responsável."""
        self.calls_alunos_por_cpf.append(cpf)
        return self.alunos_por_cpf

    def obter_informacoes_aluno(
        self,
        codigo_aluno: str,
    ) -> dict[str, Any] | None:
        """Devolve a ficha bruta ou ``None`` quando ausente."""
        self.calls_informacoes.append(codigo_aluno)
        return self.informacoes

    def obter_dados_turma(
        self,
        codigo_turma: int,
    ) -> dict[str, Any] | None:
        """Devolve a turma bruta ou ``None`` quando ausente."""
        self.calls_turma.append(codigo_turma)
        return self.turmas.get(codigo_turma)

    def obter_dados_servidor(
        self,
        codigo_rf: str,
    ) -> dict[str, Any] | None:
        """Devolve o servidor bruto ou simula a falha configurada."""
        self.calls_servidor.append(codigo_rf)
        if self.falha_servidor is not None:
            raise self.falha_servidor
        return self.servidor

    def obter_cargos(self) -> list[dict[str, Any]] | None:
        """Devolve o catálogo de cargos configurado."""
        return self.cargos


def _unidade_bruta(codigo: str, sigla: str) -> dict[str, Any]:
    """Monta um item de catalogo bruto para os testes."""
    return {
        "codigoEscola": codigo,
        "nomeEscola": f"Unidade {codigo}",
        "siglaTipoEscola": sigla,
        "nomeDRE": "DRE Ipiranga",
        "siglaDRE": "IP",
        "codigoDRE": "10",
    }


def test_listar_cargos_delega_para_o_client() -> None:
    """Retorna o catálogo bruto fornecido pelo client EOL."""
    cargos = [{"codigoCargo": 123, "nomeCargo": "Teste"}]

    resultado = EolAdapter(client=FakeClient(cargos=cargos)).listar_cargos()

    assert resultado == cargos


def test_listar_tipos_escola_normaliza_catalogo() -> None:
    """Converte o catálogo bruto de tipos no contrato tipado."""
    client = FakeClient(
        tipos_escola=[
            {"codigo": "1", "descricaoSigla": " EMEF "},
            {"codigo": 2, "descricaoSigla": "EMEI"},
        ]
    )

    tipos = EolAdapter(client=client).listar_tipos_escola()

    assert tipos == (
        TipoEscolaEol(codigo=1, descricao_sigla="EMEF"),
        TipoEscolaEol(codigo=2, descricao_sigla="EMEI"),
    )


def test_listar_dres_normaliza_catalogo() -> None:
    """Converte o catálogo bruto de DREs no contrato tipado."""
    client = FakeClient(
        dres=[
            {
                "codigoDRE": "108100",
                "nomeDRE": " DRE Butantã ",
                "siglaDRE": "DRE - BT",
            }
        ]
    )

    dres = EolAdapter(client=client).listar_dres()

    assert dres == (
        DreEol(
            codigo_dre="108100",
            nome_dre="DRE Butantã",
            sigla_dre="DRE - BT",
        ),
    )


def test_listar_todas_unidades_normaliza_catalogo() -> None:
    """Converte o catalogo bruto em contratos tipados."""
    client = FakeClient(
        unidades=[
            _unidade_bruta("094633", "EMEF"),
            _unidade_bruta("121000", "CEI DIRET"),
        ]
    )

    unidades = EolAdapter(client=client).listar_todas_unidades()

    assert unidades == (
        UnidadeEol(
            codigo_eol="094633",
            nome_escola="Unidade 094633",
            sigla_tipo_escola="EMEF",
            nome_dre="DRE Ipiranga",
            sigla_dre="IP",
            codigo_dre="10",
        ),
        UnidadeEol(
            codigo_eol="121000",
            nome_escola="Unidade 121000",
            sigla_tipo_escola="CEI DIRET",
            nome_dre="DRE Ipiranga",
            sigla_dre="IP",
            codigo_dre="10",
        ),
    )


def test_obter_dados_unidade_normaliza_payload() -> None:
    """Normaliza dados detalhados com CEP e endereço em campos separados."""
    client = FakeClient(
        dados={
            "094633": {
                "nome": "EMEF Professora Teste",
                "codigo": "094633",
                "siglaTipoEscola": "EMEF",
                "nomeDRE": "DRE Ipiranga",
                "siglaDRE": "IP",
                "codigoDRE": "10",
                "email": "emef@exemplo.gov.br",
                "telefone": "1122334455",
                "cep": "04206000",
                "tipoLogradouro": "Rua",
                "logradouro": "das Flores",
                "numero": "123",
                "bairro": "Ipiranga",
                "complemento": "Bloco B",
                "municipio": "São Paulo",
                "uf": "SP",
            }
        }
    )

    dados = EolAdapter(client=client).obter_dados_unidade("094633")

    assert dados == DadosUnidadeEol(
        nome="EMEF Professora Teste",
        codigo_eol="094633",
        sigla_tipo_escola="EMEF",
        nome_dre="DRE Ipiranga",
        sigla_dre="IP",
        codigo_dre="10",
        email="emef@exemplo.gov.br",
        telefone="1122334455",
        cep="04206-000",
        tipo_logradouro="Rua",
        logradouro="das Flores",
        bairro="Ipiranga",
        numero="123",
        complemento="Bloco B",
        municipio="São Paulo",
        uf="SP",
    )


def test_obter_dados_unidade_retorna_none_para_ausente() -> None:
    """Devolve ``None`` quando a unidade não possui dados detalhados."""
    client = FakeClient()

    dados = EolAdapter(client=client).obter_dados_unidade("094633")

    assert dados is None


def test_obter_nome_diretor_usa_cargo_padrao() -> None:
    """Consulta o diretor usando o código de cargo padrão."""
    client = FakeClient(diretores={"094633": "Diretor Teste"})

    nome = EolAdapter(client=client).obter_nome_diretor("094633")

    assert nome == "Diretor Teste"
    assert client.calls_obter_diretor == [
        ("094633", CODIGO_CARGO_DIRETOR_ESCOLA)
    ]


def test_obter_nome_diretor_com_cargo_personalizado() -> None:
    """Consulta o diretor usando um código de cargo informado."""
    client = FakeClient(diretores={"094633": "Diretor Teste"})

    nome = EolAdapter(client=client).obter_nome_diretor("094633", 9999)

    assert nome == "Diretor Teste"
    assert client.calls_obter_diretor == [("094633", 9999)]


def test_obter_nome_diretor_retorna_vazio_sem_funcionario() -> None:
    """Devolve string vazia quando a unidade não possui diretor."""
    client = FakeClient()

    nome = EolAdapter(client=client).obter_nome_diretor("094633")

    assert nome == ""


def test_filtrar_unidades_recreio_por_sigla() -> None:
    """Mantém apenas as unidades com tipo de UE elegível."""
    unidades = (
        UnidadeEol(
            codigo_eol="1",
            nome_escola="EMEF",
            sigla_tipo_escola="EMEF",
            nome_dre="DRE",
            sigla_dre="DR",
            codigo_dre="1",
        ),
        UnidadeEol(
            codigo_eol="2",
            nome_escola="Outro",
            sigla_tipo_escola="OUTRO",
            nome_dre="DRE",
            sigla_dre="DR",
            codigo_dre="1",
        ),
        UnidadeEol(
            codigo_eol="3",
            nome_escola="CEI DIRET",
            sigla_tipo_escola="CEI DIRET",
            nome_dre="DRE",
            sigla_dre="DR",
            codigo_dre="1",
        ),
    )

    filtradas = EolAdapter(client=FakeClient()).filtrar_unidades_recreio(
        unidades
    )

    assert [u.codigo_eol for u in filtradas] == ["1", "3"]


def test_enriquecer_unidades_agrega_dados_e_diretor() -> None:
    """Enriquece unidades com dados detalhados e nome do diretor."""
    client = FakeClient(
        dados={
            "094633": {
                "nome": "EMEF Professora Teste",
                "email": "emef@exemplo.gov.br",
                "telefone": "1122334455",
                "cep": "04206000",
                "tipoLogradouro": "Rua",
                "logradouro": "das Flores",
                "numero": "123",
                "bairro": "Ipiranga",
            }
        },
        diretores={"094633": "Diretor Teste"},
    )
    unidades = (
        UnidadeEol(
            codigo_eol="094633",
            nome_escola="Unidade 094633",
            sigla_tipo_escola="EMEF",
            nome_dre="DRE Ipiranga",
            sigla_dre="IP",
            codigo_dre="10",
        ),
    )

    enriquecidas = EolAdapter(client=client).enriquecer_unidades(unidades)

    assert enriquecidas == (
        UnidadeRecreioEol(
            codigo_eol="094633",
            nome_escola="EMEF Professora Teste",
            sigla_tipo_escola="EMEF",
            nome_dre="DRE Ipiranga",
            sigla_dre="IP",
            codigo_dre="10",
            email="emef@exemplo.gov.br",
            telefone="1122334455",
            cep="04206-000",
            tipo_logradouro="Rua",
            logradouro="das Flores",
            bairro="Ipiranga",
            numero="123",
            complemento="",
            nome_diretor="Diretor Teste",
        ),
    )


def test_enriquecer_unidades_tolera_falha_parcial() -> None:
    """Mantém os dados básicos quando o enriquecimento falha pontualmente."""
    client = FakeClient(
        dados={"094633": {"nome": "EMEF Teste"}},
        diretores={"094633": "Diretor Teste"},
        falhas_dados={"121000"},
    )
    unidades = (
        UnidadeEol(
            codigo_eol="094633",
            nome_escola="Unidade 094633",
            sigla_tipo_escola="EMEF",
            nome_dre="DRE Ipiranga",
            sigla_dre="IP",
            codigo_dre="10",
        ),
        UnidadeEol(
            codigo_eol="121000",
            nome_escola="Unidade 121000",
            sigla_tipo_escola="CEI DIRET",
            nome_dre="DRE Ipiranga",
            sigla_dre="IP",
            codigo_dre="10",
        ),
    )

    enriquecidas = EolAdapter(client=client).enriquecer_unidades(unidades)

    por_eol = {u.codigo_eol: u for u in enriquecidas}
    assert por_eol["094633"].nome_escola == "EMEF Teste"
    assert por_eol["094633"].nome_diretor == "Diretor Teste"
    assert por_eol["121000"].nome_escola == "Unidade 121000"
    assert por_eol["121000"].nome_diretor == ""


def test_enriquecer_unidade_tolera_falha_na_consulta_do_diretor() -> None:
    """Mantém dados da unidade quando a consulta do diretor falha."""
    client = FakeClient(
        dados={"094633": {"nome": "EMEF Teste"}},
        falhas_diretores={"094633"},
    )
    unidade = UnidadeEol(
        codigo_eol="094633",
        nome_escola="Unidade 094633",
        sigla_tipo_escola="EMEF",
        nome_dre="DRE",
        sigla_dre="DR",
        codigo_dre="1",
    )

    enriquecida = EolAdapter(client=client).enriquecer_unidades((unidade,))

    assert enriquecida[0].nome_escola == "EMEF Teste"
    assert enriquecida[0].nome_diretor == ""


def test_enriquecer_unidades_usa_fallback_para_falha_inesperada(
    monkeypatch,
) -> None:
    """Mantém dados básicos quando o enriquecimento lança erro."""
    unidade = UnidadeEol(
        codigo_eol="094633",
        nome_escola="Unidade 094633",
        sigla_tipo_escola="EMEF",
        nome_dre="DRE",
        sigla_dre="DR",
        codigo_dre="1",
    )
    adapter = EolAdapter(client=FakeClient())

    def _falhar(_unidade: UnidadeEol) -> UnidadeRecreioEol:
        raise RuntimeError("falha inesperada")

    monkeypatch.setattr(adapter, "_enriquecer_unidade", _falhar)

    enriquecida = adapter.enriquecer_unidades((unidade,))

    assert enriquecida[0].codigo_eol == "094633"
    assert enriquecida[0].nome_escola == "Unidade 094633"
    assert enriquecida[0].email == ""


def test_enriquecer_unidades_ordena_por_nome_e_codigo() -> None:
    """Ordena as unidades enriquecidas por nome de escola e código EOL."""
    client = FakeClient()
    unidades = (
        UnidadeEol(
            codigo_eol="2",
            nome_escola="Bravo",
            sigla_tipo_escola="EMEF",
            nome_dre="DRE",
            sigla_dre="DR",
            codigo_dre="1",
        ),
        UnidadeEol(
            codigo_eol="1",
            nome_escola="Alfa",
            sigla_tipo_escola="EMEF",
            nome_dre="DRE",
            sigla_dre="DR",
            codigo_dre="1",
        ),
    )

    enriquecidas = EolAdapter(client=client).enriquecer_unidades(unidades)

    assert [u.codigo_eol for u in enriquecidas] == ["1", "2"]


def test_enriquecer_unidades_retorna_vazio_sem_unidades() -> None:
    """Devolve tupla vazia quando não há unidades para enriquecer."""
    enriquecidas = EolAdapter(client=FakeClient()).enriquecer_unidades(())

    assert enriquecidas == ()


def test_listar_unidades_por_dre_enriquece_e_ordena() -> None:
    """Enriquece unidades da DRE e ordena a resposta normalizada."""
    client = FakeClient(
        unidades_por_dre=[
            {"codigoUe": "000281", "nomeUe": "Vera Lúcia"},
            {"codigoUe": "000256", "nomeUe": "Wilma Alvarenga"},
        ],
        dados={
            "000281": {
                "codigo": "000281",
                "nome": "Vera Lúcia Detalhada",
                "siglaTipoEscola": "EMEF",
                "nomeDRE": "DRE Itaquera",
                "siglaDRE": "DRE-IQ",
                "codigoDRE": "108200",
            },
            "000256": {
                "codigo": "000256",
                "nome": "Wilma Alvarenga Detalhada",
                "siglaTipoEscola": "EMEI",
                "nomeDRE": "DRE Itaquera",
                "siglaDRE": "DRE-IQ",
                "codigoDRE": "108200",
            },
        },
    )

    adapter = EolAdapter(client=client, max_workers=1)
    unidades = adapter.listar_unidades_por_dre(" 108200 ")

    assert client.calls_unidades_por_dre == ["108200"]
    assert client.calls_obter_dados == ["000281", "000256"]
    assert [unidade.codigo_eol for unidade in unidades] == [
        "000281",
        "000256",
    ]
    assert unidades[0] == UnidadeEol(
        codigo_eol="000281",
        nome_escola="Vera Lúcia Detalhada",
        sigla_tipo_escola="EMEF",
        nome_dre="DRE Itaquera",
        sigla_dre="DRE-IQ",
        codigo_dre="108200",
    )


def test_listar_unidades_por_dre_usa_catalogo_sem_detalhes() -> None:
    """Usa campos codigoUe/nomeUe quando a consulta detalhada retorna 404."""
    client = FakeClient(
        unidades_por_dre=[
            {
                "codigoUe": "000256",
                "nomeUe": "Wilma Alvarenga",
                "codigoIntegracao": "162200000650000",
            }
        ]
    )

    unidades = EolAdapter(client=client).listar_unidades_por_dre("108200")

    assert unidades == (
        UnidadeEol(
            codigo_eol="000256",
            nome_escola="Wilma Alvarenga",
            sigla_tipo_escola="",
            nome_dre="",
            sigla_dre="",
            codigo_dre="108200",
        ),
    )
    assert client.calls_obter_dados == ["000256"]


def test_listar_unidades_por_dre_usa_catalogo_quando_detalhes_vazios() -> None:
    """Mantém dados básicos quando os campos detalhados estão vazios."""
    client = FakeClient(
        unidades_por_dre=[
            {
                "codigoUe": "000256",
                "nomeUe": "Wilma Alvarenga",
                "nomeDre": "DRE Itaquera",
                "siglaDre": "DRE-IQ",
            }
        ],
        dados={
            "000256": {
                "codigo": "",
                "nome": "",
                "siglaTipoEscola": "",
                "nomeDRE": "",
                "siglaDRE": "",
                "codigoDRE": "",
            }
        },
    )

    unidades = EolAdapter(client=client).listar_unidades_por_dre("108200")

    assert unidades == (
        UnidadeEol(
            codigo_eol="000256",
            nome_escola="Wilma Alvarenga",
            sigla_tipo_escola="",
            nome_dre="DRE Itaquera",
            sigla_dre="DRE-IQ",
            codigo_dre="108200",
        ),
    )


def test_listar_unidades_por_dre_normaliza_chaves_legadas() -> None:
    """Aceita aliases do catálogo anterior quando ainda estiverem presentes."""
    client = FakeClient(
        unidades_por_dre=[
            {
                "codigoEol": "000256",
                "nomeOficial": "Wilma Alvarenga",
                "nomeDRE": "DRE Itaquera",
                "siglaDRE": "DRE-IQ",
                "codigoDRE": "108200",
            }
        ]
    )

    unidades = EolAdapter(client=client).listar_unidades_por_dre("108200")

    assert unidades[0] == UnidadeEol(
        codigo_eol="000256",
        nome_escola="Wilma Alvarenga",
        sigla_tipo_escola="",
        nome_dre="DRE Itaquera",
        sigla_dre="DRE-IQ",
        codigo_dre="108200",
    )


def test_listar_unidades_por_dre_retorna_vazio_sem_codigo_eol() -> None:
    """Ignora registros do catálogo sem código EOL utilizável."""
    client = FakeClient(unidades_por_dre=[{}, {"codigoUe": " "}])

    unidades = EolAdapter(client=client).listar_unidades_por_dre("108200")

    assert unidades == ()
    assert client.calls_obter_dados == []


def test_listar_unidades_por_dre_propaga_falha_dos_detalhes() -> None:
    """Propaga falha externa ao consultar detalhes individuais da unidade."""
    client = FakeClient(
        unidades_por_dre=[{"codigoUe": "000256", "nomeUe": "Wilma"}],
        falhas_dados={"000256"},
    )
    adapter = EolAdapter(client=client)

    with pytest.raises(EolIndisponivelError):
        adapter.listar_unidades_por_dre("108200")


def test_listar_unidades_diretas_recreio_integra_fluxo() -> None:
    """Integra filtro por tipo de UE, limite e enriquecimento."""
    client = FakeClient(
        unidades=[
            _unidade_bruta("094633", "EMEF"),
            _unidade_bruta("121000", "CEI DIRET"),
            _unidade_bruta("300000", "OUTRO"),
        ],
        diretores={"094633": "Diretor A", "121000": "Diretor B"},
    )

    unidades = EolAdapter(client=client).listar_unidades_diretas_recreio()

    assert [u.codigo_eol for u in unidades] == ["094633", "121000"]
    assert unidades[0].nome_diretor == "Diretor A"
    assert unidades[1].nome_diretor == "Diretor B"


def test_listar_unidades_diretas_recreio_aplica_limite() -> None:
    """Limita a quantidade de unidades antes do enriquecimento."""
    client = FakeClient(
        unidades=[
            _unidade_bruta("094633", "EMEF"),
            _unidade_bruta("121000", "CEI DIRET"),
        ]
    )

    unidades = EolAdapter(client=client).listar_unidades_diretas_recreio(
        limite=1
    )

    assert [u.codigo_eol for u in unidades] == ["094633"]


def _aluno_bruto() -> dict[str, Any]:
    """Monta o aluno bruto usado na consulta do participante."""
    return {
        "codigoAluno": 1234567,
        "tipoTurno": 1,
        "anoLetivo": 2026,
        "nomeAluno": "Aluna de Teste",
        "nomeSocialAluno": "Aluna",
        "codigoSituacaoMatricula": 1,
        "situacaoMatricula": "Ativo",
        "dataSituacao": "2026-02-01",
        "dataNascimento": "2015-03-10",
        "numeroAlunoChamada": "12",
        "codigoTurma": 99,
        "nomeResponsavel": "Maria Responsavel",
        "tipoResponsavel": "Mae",
        "celularResponsavel": "11999999999",
        "dataAtualizacaoContato": "2026-01-15",
        "codigoTipoTurma": 3,
        "turmaNome": "1A",
        "etapaEnsino": "EFI",
        "cicloEnsino": "C1",
        "descEtapaEnsino": "Ensino Fundamental",
        "descCicloEnsino": "Ciclo 1",
        "dataAtualizacaoTabela": "2026-02-01",
    }


def _informacoes_brutas() -> dict[str, Any]:
    """Monta a ficha bruta com o endereço de exemplo da tarefa."""
    return {
        "nomeMae": "Maria Mae",
        "sexo": "F",
        "grupoEtnico": "Nao declarado",
        "nacionalidade": "Brasileira",
        "ehImigrante": False,
        "nis": "23703487417",
        "cns": None,
        "endereco": {
            "id": 28647483,
            "nro": "72",
            "complemento": None,
            "bairro": "VILA SANTA CRUZ ZONA LESTE",
            "cep": 8411010,
            "nomeMunicipio": "SAO PAULO",
            "siglaUF": "SP",
            "tipologradouro": "Rua",
            "logradouro": "DA PASSAGEM FUNDA",
        },
    }


def _participante_esperado() -> ParticipanteRedeEol:
    """Monta o participante já unido e normalizado."""
    return ParticipanteRedeEol(
        codigo_aluno=1234567,
        tipo_turno=1,
        ano_letivo=2026,
        nome_aluno="Aluna de Teste",
        nome_social_aluno="Aluna",
        codigo_situacao_matricula=1,
        situacao_matricula="Ativo",
        data_situacao="2026-02-01",
        data_nascimento="2015-03-10",
        numero_aluno_chamada="12",
        codigo_turma=99,
        nome_responsavel="Maria Responsavel",
        tipo_responsavel="Mae",
        celular_responsavel="11999999999",
        data_atualizacao_contato="2026-01-15",
        codigo_tipo_turma=3,
        turma_nome="1A",
        etapa_ensino="EFI",
        ciclo_ensino="C1",
        desc_etapa_ensino="Ensino Fundamental",
        desc_ciclo_ensino="Ciclo 1",
        data_atualizacao_tabela="2026-02-01",
        nome_mae="Maria Mae",
        sexo="F",
        grupo_etnico="Nao declarado",
        nacionalidade="Brasileira",
        eh_imigrante=False,
        nis="23703487417",
        cns="",
        numero="72",
        complemento="",
        bairro="VILA SANTA CRUZ ZONA LESTE",
        cep="08411-010",
        cidade="SAO PAULO",
        uf="SP",
        tipo_logradouro="Rua",
        logradouro="DA PASSAGEM FUNDA",
    )


def test_listar_alunos_normaliza_payload() -> None:
    """Converte o aluno bruto em ``AlunoEol``."""
    client = FakeClient(alunos=[_aluno_bruto()])

    alunos = EolAdapter(client=client).listar_alunos("1234567")

    assert alunos == (
        AlunoEol(
            codigo_aluno=1234567,
            tipo_turno=1,
            ano_letivo=2026,
            nome_aluno="Aluna de Teste",
            nome_social_aluno="Aluna",
            codigo_situacao_matricula=1,
            situacao_matricula="Ativo",
            data_situacao="2026-02-01",
            data_nascimento="2015-03-10",
            numero_aluno_chamada="12",
            codigo_turma=99,
            nome_responsavel="Maria Responsavel",
            tipo_responsavel="Mae",
            celular_responsavel="11999999999",
            data_atualizacao_contato="2026-01-15",
            codigo_tipo_turma=3,
            turma_nome="1A",
            etapa_ensino="EFI",
            ciclo_ensino="C1",
            desc_etapa_ensino="Ensino Fundamental",
            desc_ciclo_ensino="Ciclo 1",
            data_atualizacao_tabela="2026-02-01",
        ),
    )


def test_listar_alunos_por_cpf_responsavel_normaliza_payload() -> None:
    """Converte os alunos brutos do responsável em ``AlunoEol``."""
    client = FakeClient(alunos_por_cpf=[_aluno_bruto()])

    alunos = EolAdapter(client=client).listar_alunos_por_cpf_responsavel(
        "123.456.789-09"
    )

    assert alunos == (
        AlunoEol(
            codigo_aluno=1234567,
            tipo_turno=1,
            ano_letivo=2026,
            nome_aluno="Aluna de Teste",
            nome_social_aluno="Aluna",
            codigo_situacao_matricula=1,
            situacao_matricula="Ativo",
            data_situacao="2026-02-01",
            data_nascimento="2015-03-10",
            numero_aluno_chamada="12",
            codigo_turma=99,
            nome_responsavel="Maria Responsavel",
            tipo_responsavel="Mae",
            celular_responsavel="11999999999",
            data_atualizacao_contato="2026-01-15",
            codigo_tipo_turma=3,
            turma_nome="1A",
            etapa_ensino="EFI",
            ciclo_ensino="C1",
            desc_etapa_ensino="Ensino Fundamental",
            desc_ciclo_ensino="Ciclo 1",
            data_atualizacao_tabela="2026-02-01",
        ),
    )
    assert client.calls_alunos_por_cpf == ["123.456.789-09"]


def test_listar_alunos_trata_inteiro_ausente_ou_bool() -> None:
    """Inteiro ausente ou bool vira zero."""
    client = FakeClient(
        alunos=[
            {
                "codigoAluno": None,
                "tipoTurno": True,
                "anoLetivo": 2026,
            }
        ]
    )

    aluno = EolAdapter(client=client).listar_alunos("1234567")[0]

    assert aluno.codigo_aluno == 0
    assert aluno.tipo_turno == 0
    assert aluno.ano_letivo == 2026
    assert aluno.nome_aluno == ""
    assert aluno.data_nascimento == ""


def test_listar_alunos_formata_data_de_nascimento() -> None:
    """Data com horário da SME vira ``AAAA-MM-DD``."""
    client = FakeClient(alunos=[{"dataNascimento": "2013-10-16T00:00:00"}])

    aluno = EolAdapter(client=client).listar_alunos("1234567")[0]

    assert aluno.data_nascimento == "2013-10-16"


def test_listar_alunos_por_cpf_prioriza_data_nascimento_aluno() -> None:
    """Na consulta por responsável, ``dataNascimentoAluno`` vem antes de ``dataNascimento``."""
    client = FakeClient(
        alunos_por_cpf=[
            {
                "codigoAluno": 8665752,
                "dataNascimento": "1985-04-15T00:00:00",
                "dataNascimentoAluno": "2025-02-27T00:00:00",
            },
        ],
    )

    aluno = EolAdapter(client=client).listar_alunos_por_cpf_responsavel(
        "02858965129",
    )[0]

    assert aluno.data_nascimento == "2025-02-27"


def test_obter_informacoes_aluno_normaliza_endereco() -> None:
    """Achata o endereço e formata o CEP numérico."""
    client = FakeClient(informacoes=_informacoes_brutas())

    ficha = EolAdapter(client=client).obter_informacoes_aluno("1234567")

    assert ficha == InformacoesAlunoEol(
        nome_mae="Maria Mae",
        sexo="F",
        grupo_etnico="Nao declarado",
        nacionalidade="Brasileira",
        eh_imigrante=False,
        nis="23703487417",
        cns="",
        numero="72",
        complemento="",
        bairro="VILA SANTA CRUZ ZONA LESTE",
        cep="08411-010",
        cidade="SAO PAULO",
        uf="SP",
        tipo_logradouro="Rua",
        logradouro="DA PASSAGEM FUNDA",
    )


def test_obter_informacoes_aluno_trata_endereco_ausente() -> None:
    """Endereço nulo e flag que não é bool viram vazio e falso."""
    client = FakeClient(
        informacoes={"endereco": None, "ehImigrante": None, "cns": None}
    )

    ficha = EolAdapter(client=client).obter_informacoes_aluno("1234567")

    assert ficha == InformacoesAlunoEol(
        nome_mae="",
        sexo="",
        grupo_etnico="",
        nacionalidade="",
        eh_imigrante=False,
        nis="",
        cns="",
        numero="",
        complemento="",
        bairro="",
        cep="",
        cidade="",
        uf="",
        tipo_logradouro="",
        logradouro="",
    )


def test_obter_informacoes_aluno_retorna_none_para_ausente() -> None:
    """Devolve ``None`` quando a ficha não existe."""
    client = FakeClient()

    ficha = EolAdapter(client=client).obter_informacoes_aluno("1234567")

    assert ficha is None


def test_consultar_participante_devolve_none_sem_chamar_ficha() -> None:
    """Lista vazia devolve ``None`` e não consulta a ficha."""
    client = FakeClient(alunos=[])

    participante = EolAdapter(client=client).consultar_participante("1234567")

    assert participante is None
    assert client.calls_informacoes == []
    assert client.calls_turma == []


def test_consultar_participante_une_aluno_e_ficha() -> None:
    """Os dois payloads viram um participante com CEP formatado."""
    client = FakeClient(
        alunos=[_aluno_bruto()],
        informacoes=_informacoes_brutas(),
    )

    participante = EolAdapter(client=client).consultar_participante("1234567")

    assert participante == _participante_esperado()
    assert client.calls_informacoes == ["1234567"]


def test_consultar_participante_mantem_aluno_quando_ficha_ausente() -> None:
    """Ficha 404 preserva o aluno e deixa o endereço vazio."""
    client = FakeClient(alunos=[_aluno_bruto()])

    participante = EolAdapter(client=client).consultar_participante("1234567")

    assert participante == ParticipanteRedeEol(
        codigo_aluno=1234567,
        tipo_turno=1,
        ano_letivo=2026,
        nome_aluno="Aluna de Teste",
        nome_social_aluno="Aluna",
        codigo_situacao_matricula=1,
        situacao_matricula="Ativo",
        data_situacao="2026-02-01",
        data_nascimento="2015-03-10",
        numero_aluno_chamada="12",
        codigo_turma=99,
        nome_responsavel="Maria Responsavel",
        tipo_responsavel="Mae",
        celular_responsavel="11999999999",
        data_atualizacao_contato="2026-01-15",
        codigo_tipo_turma=3,
        turma_nome="1A",
        etapa_ensino="EFI",
        ciclo_ensino="C1",
        desc_etapa_ensino="Ensino Fundamental",
        desc_ciclo_ensino="Ciclo 1",
        data_atualizacao_tabela="2026-02-01",
        nome_mae="",
        sexo="",
        grupo_etnico="",
        nacionalidade="",
        eh_imigrante=False,
        nis="",
        cns="",
        numero="",
        complemento="",
        bairro="",
        cep="",
        cidade="",
        uf="",
        tipo_logradouro="",
        logradouro="",
    )
    assert client.calls_informacoes == ["1234567"]


def test_consultar_participante_por_cpf_vazio_nao_chama_ficha() -> None:
    """Lista vazia devolve ``None`` e não consulta a ficha."""
    client = FakeClient(alunos_por_cpf=[])

    participante = EolAdapter(client=client).consultar_participante_por_cpf(
        "123.456.789-09"
    )

    assert participante is None
    assert client.calls_informacoes == []


def test_consultar_participante_por_cpf_usa_o_primeiro_codigo() -> None:
    """O primeiro código reusa a consulta do participante."""
    client = FakeClient(
        alunos_por_cpf=[_aluno_bruto(), {"codigoAluno": 1}],
        alunos=[_aluno_bruto()],
        informacoes=_informacoes_brutas(),
    )

    participante = EolAdapter(client=client).consultar_participante_por_cpf(
        "123.456.789-09"
    )

    assert participante == _participante_esperado()
    assert client.calls_informacoes == ["1234567"]


def test_consultar_participante_por_cpf_aceita_codigo_em_texto() -> None:
    """A SME envia codigoAluno como texto na consulta por CPF."""
    bruto = _aluno_bruto()
    bruto["codigoAluno"] = "1234567"
    client = FakeClient(
        alunos_por_cpf=[bruto],
        alunos=[_aluno_bruto()],
        informacoes=_informacoes_brutas(),
    )

    participante = EolAdapter(client=client).consultar_participante_por_cpf(
        "12345678909"
    )

    assert participante == _participante_esperado()
    assert client.calls_informacoes == ["1234567"]


def test_consultar_participante_por_cpf_devolve_none_sem_codigo() -> None:
    """Código ausente ou zero no primeiro item devolve ``None``."""
    client = FakeClient(
        alunos_por_cpf=[{"codigoAluno": 0}, _aluno_bruto()],
        alunos=[_aluno_bruto()],
        informacoes=_informacoes_brutas(),
    )

    participante = EolAdapter(client=client).consultar_participante_por_cpf(
        "12345678909"
    )

    assert participante is None
    assert client.calls_informacoes == []


def test_consultar_participante_busca_turma_do_ultimo_registro() -> None:
    """Nome segue o primeiro registro e a turma segue o último código."""
    primeiro = _aluno_bruto()
    primeiro["codigoTurma"] = 10
    ultimo = _aluno_bruto()
    ultimo["codigoTurma"] = 3026805
    ultimo["nomeAluno"] = "Outro Nome"
    client = FakeClient(
        alunos=[primeiro, ultimo],
        informacoes=_informacoes_brutas(),
        turmas={
            3026805: {
                "codigo": 3026805,
                "nomeTurma": " 7C ",
                "ano": 7,
            }
        },
    )

    participante = EolAdapter(client=client).consultar_participante("1234567")

    assert participante is not None
    assert participante.nome_aluno == "Aluna de Teste"
    assert participante.codigo_turma == 10
    assert participante.turma_nome == "1A"
    assert participante.nome_turma == "7C"
    assert participante.ano == "7"
    assert participante.unidade_educacional == ""
    assert client.calls_turma == [3026805]
    assert client.calls_obter_dados == []


def test_consultar_participante_nao_busca_turma_sem_codigo() -> None:
    """Código ausente ou zero no último registro não chama a turma."""
    ultimo = _aluno_bruto()
    ultimo["codigoTurma"] = 0
    client = FakeClient(
        alunos=[_aluno_bruto(), ultimo],
        informacoes=_informacoes_brutas(),
    )

    participante = EolAdapter(client=client).consultar_participante("1234567")

    assert participante is not None
    assert participante.nome_turma == ""
    assert participante.ano == ""
    assert participante.unidade_educacional == ""
    assert client.calls_turma == []
    assert client.calls_obter_dados == []


def test_consultar_participante_mantem_aluno_sem_turma() -> None:
    """Turma inexistente preserva o aluno e deixa nome e ano vazios."""
    client = FakeClient(
        alunos=[_aluno_bruto()],
        informacoes=_informacoes_brutas(),
    )

    participante = EolAdapter(client=client).consultar_participante("1234567")

    assert participante == _participante_esperado()
    assert client.calls_turma == [99]
    assert client.calls_obter_dados == []


def test_consultar_participante_busca_unidade_da_turma() -> None:
    """A unidade segue o ueCodigo da turma do último registro."""
    client = FakeClient(
        alunos=[_aluno_bruto()],
        informacoes=_informacoes_brutas(),
        turmas={
            99: {
                "codigo": 99,
                "nomeTurma": "7C",
                "ano": "7",
                "ueCodigo": " 094633 ",
            }
        },
        dados={
            "094633": {
                "nome": " EMEF Professora Teste ",
                "codigo": "094633",
                "siglaTipoEscola": " EMEF ",
            }
        },
    )

    participante = EolAdapter(client=client).consultar_participante("1234567")

    assert participante is not None
    assert participante.nome_turma == "7C"
    assert participante.unidade_educacional == "EMEF Professora Teste"
    assert participante.unidade_educacional_codigo_eol == "094633"
    assert participante.unidade_educacional_tipo == "EMEF"
    assert client.calls_turma == [99]
    assert client.calls_obter_dados == ["094633"]


def test_consultar_participante_nao_busca_unidade_sem_codigo() -> None:
    """Código de escola ausente ou zero não chama a unidade."""
    client = FakeClient(
        alunos=[_aluno_bruto()],
        informacoes=_informacoes_brutas(),
        turmas={
            99: {
                "codigo": 99,
                "nomeTurma": "7C",
                "ano": "7",
                "ueCodigo": 0,
            }
        },
    )

    participante = EolAdapter(client=client).consultar_participante("1234567")

    assert participante is not None
    assert participante.nome_turma == "7C"
    assert participante.unidade_educacional == ""
    assert participante.unidade_educacional_codigo_eol == ""
    assert participante.unidade_educacional_tipo == ""
    assert client.calls_obter_dados == []


def test_consultar_participante_mantem_aluno_sem_unidade() -> None:
    """Unidade inexistente preserva o aluno e deixa os campos vazios."""
    client = FakeClient(
        alunos=[_aluno_bruto()],
        informacoes=_informacoes_brutas(),
        turmas={
            99: {
                "codigo": 99,
                "nomeTurma": "7C",
                "ano": "7",
                "ueCodigo": "094633",
            }
        },
    )

    participante = EolAdapter(client=client).consultar_participante("1234567")

    assert participante is not None
    assert participante.nome_turma == "7C"
    assert participante.unidade_educacional == ""
    assert participante.unidade_educacional_codigo_eol == ""
    assert participante.unidade_educacional_tipo == ""
    assert client.calls_obter_dados == ["094633"]


def test_consultar_participante_por_cpf_herda_unidade() -> None:
    """A consulta por CPF reusa a unidade da turma do último registro."""
    client = FakeClient(
        alunos_por_cpf=[_aluno_bruto()],
        alunos=[_aluno_bruto()],
        informacoes=_informacoes_brutas(),
        turmas={
            99: {
                "codigo": 99,
                "nomeTurma": "7C",
                "ano": "7",
                "ueCodigo": "094633",
            }
        },
        dados={
            "094633": {
                "nome": "EMEF Professora Teste",
                "codigo": "094633",
                "siglaTipoEscola": "EMEF",
            }
        },
    )

    participante = EolAdapter(client=client).consultar_participante_por_cpf(
        "123.456.789-09"
    )

    assert participante is not None
    assert participante.unidade_educacional == "EMEF Professora Teste"
    assert participante.unidade_educacional_codigo_eol == "094633"
    assert participante.unidade_educacional_tipo == "EMEF"
    assert client.calls_obter_dados == ["094633"]


def test_consultar_participante_por_cpf_herda_turma_do_ultimo() -> None:
    """A consulta por CPF reusa a turma do último registro do aluno."""
    primeiro = _aluno_bruto()
    primeiro["codigoTurma"] = 10
    ultimo = _aluno_bruto()
    ultimo["codigoTurma"] = 3026805
    client = FakeClient(
        alunos_por_cpf=[_aluno_bruto(), {"codigoAluno": 1}],
        alunos=[primeiro, ultimo],
        informacoes=_informacoes_brutas(),
        turmas={3026805: {"codigo": 3026805, "nomeTurma": "7C", "ano": "7"}},
    )

    participante = EolAdapter(client=client).consultar_participante_por_cpf(
        "123.456.789-09"
    )

    assert participante is not None
    assert participante.codigo_aluno == 1234567
    assert participante.nome_turma == "7C"
    assert participante.ano == "7"
    assert client.calls_informacoes == ["1234567"]
    assert client.calls_turma == [3026805]


def _servidor_bruto() -> dict[str, Any]:
    """Monta o payload de exemplo da consulta por registro funcional."""
    return {
        "rf": "8080640",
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


def _servidor_esperado() -> ServidorEol:
    """Monta o servidor já normalizado a partir do exemplo."""
    return ServidorEol(
        rf="8080640",
        cpf="22712612876",
        email="vania.montefusco@sme.prefeitura.sp.gov.br",
        nome="VANIA FERREIRA DA SILVA CANEKI",
        cargos=(
            CargoServidorEol(
                codigo_cargo=2640,
                descricao_cargo="ASSISTENTE TECNICO DE EDUCACAO I",
                codigo_unidade="121000",
                descricao_unidade=(
                    "COORDENADORIA DOS CENTROS EDUCACIONAIS "
                    "UNIFICADOS - COCEU"
                ),
                codigo_dre="121000",
                contrato_externo=False,
            ),
        ),
    )


def test_consultar_servidor_normaliza_payload() -> None:
    """Converte o exemplo da SME em nome, cargo, unidade, e-mail e CPF."""
    client = FakeClient(servidor=_servidor_bruto())

    servidor = EolAdapter(client=client).consultar_servidor(" 8080640 ")

    assert servidor == _servidor_esperado()
    assert client.calls_servidor == [" 8080640 "]


def test_consultar_servidor_limpa_textos_e_ignora_cargo_invalido() -> None:
    """Texto com borda some e item de cargo que não é objeto é ignorado."""
    bruto = _servidor_bruto()
    bruto["nome"] = " VANIA FERREIRA DA SILVA CANEKI "
    bruto["email"] = " vania.montefusco@sme.prefeitura.sp.gov.br "
    bruto["cargos"] = [
        {
            "descricaoCargo": " ASSISTENTE TECNICO DE EDUCACAO I ",
            "codigoUnidade": " 121000 ",
            "descricaoUnidade": " COCEU ",
            "codigoDre": " 121000 ",
            "contratoExterno": "false",
        },
        "item-invalido",
    ]
    client = FakeClient(servidor=bruto)

    servidor = EolAdapter(client=client).consultar_servidor("8080640")

    assert servidor.nome == "VANIA FERREIRA DA SILVA CANEKI"
    assert servidor.email == "vania.montefusco@sme.prefeitura.sp.gov.br"
    assert servidor.cargos == (
        CargoServidorEol(
            codigo_cargo=0,
            descricao_cargo="ASSISTENTE TECNICO DE EDUCACAO I",
            codigo_unidade="121000",
            descricao_unidade="COCEU",
            codigo_dre="121000",
            contrato_externo=False,
        ),
    )


def test_consultar_servidor_aceita_servidor_sem_cargos() -> None:
    """Servidor localizado sem lista de cargos continua encontrado."""
    bruto = _servidor_bruto()
    bruto["cargos"] = None
    client = FakeClient(servidor=bruto)

    servidor = EolAdapter(client=client).consultar_servidor("8080640")

    assert servidor.nome == "VANIA FERREIRA DA SILVA CANEKI"
    assert servidor.cargos == ()


def test_consultar_servidor_nao_esconde_flag_que_nao_e_bool() -> None:
    """Só ``inexistenteEol`` booleano verdadeiro significa RF ausente."""
    bruto = _servidor_bruto()
    bruto["inexistenteEol"] = "true"
    client = FakeClient(servidor=bruto)

    servidor = EolAdapter(client=client).consultar_servidor("8080640")

    assert servidor == _servidor_esperado()


def test_consultar_servidor_rejeita_rf_ausente() -> None:
    """HTTP 404 vira a mensagem de servidor não encontrado."""
    client = FakeClient()
    adapter = EolAdapter(client=client)

    with pytest.raises(
        ServidorNaoEncontradoError,
        match="Não foi possível encontrar o servidor com o RF informado.",
    ):
        adapter.consultar_servidor("8080640")


@pytest.mark.parametrize(
    "resposta",
    [
        FakeResponse(status_code=204, data={}),
        FakeResponse(status_code=200, content=b""),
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
    ],
)
def test_consultar_servidor_trata_ausencia_como_nao_encontrado(
    settings: Any,
    resposta: FakeResponse,
) -> None:
    """HTTP 204, corpo vazio e 601 usam a mensagem de RF não localizado."""
    settings.AUTH_API_BASE_URL = "https://eol.exemplo.gov.br"
    settings.AUTH_API_EOL_KEY = "api-key"
    settings.AUTH_API_CONNECT_TIMEOUT_SECONDS = 5
    settings.AUTH_API_TIMEOUT_SECONDS = 60
    adapter = EolAdapter(client=EolClient(session=FakeSession(resposta)))

    with pytest.raises(
        ServidorNaoEncontradoError,
        match="Não foi possível encontrar o servidor com o RF informado.",
    ):
        adapter.consultar_servidor("8080640")


def test_consultar_servidor_rejeita_inexistente_na_eol() -> None:
    """``inexistenteEol`` verdadeiro também é RF não encontrado."""
    bruto = _servidor_bruto()
    bruto["inexistenteEol"] = True
    bruto["nome"] = "VANIA FERREIRA DA SILVA CANEKI"
    client = FakeClient(servidor=bruto)
    adapter = EolAdapter(client=client)

    with pytest.raises(
        ServidorNaoEncontradoError,
        match="Não foi possível encontrar o servidor com o RF informado.",
    ):
        adapter.consultar_servidor("8080640")


def test_consultar_servidor_traduz_falha_de_rede() -> None:
    """Falha da fonte vira mensagem estável e preserva a causa."""
    origem = EolIndisponivelError("falha de rede")
    client = FakeClient(falha_servidor=origem)
    adapter = EolAdapter(client=client)

    with pytest.raises(
        ConsultaServidorIndisponivelError,
        match="A consulta não pôde ser realizada. Tente novamente.",
    ) as contexto:
        adapter.consultar_servidor("8080640")

    assert contexto.value.__cause__ is origem


def test_consultar_servidor_traduz_contrato_invalido() -> None:
    """Corpo fora do contrato também permite nova tentativa."""
    origem = EolContratoError("formato inesperado")
    client = FakeClient(falha_servidor=origem)
    adapter = EolAdapter(client=client)

    with pytest.raises(
        ConsultaServidorIndisponivelError,
        match="A consulta não pôde ser realizada. Tente novamente.",
    ) as contexto:
        adapter.consultar_servidor("8080640")

    assert contexto.value.__cause__ is origem


def test_consultar_servidor_propaga_erro_de_configuracao() -> None:
    """Configuração ausente não vira falha retentável da consulta."""
    client = FakeClient(
        falha_servidor=EolConfigError("AUTH_API_BASE_URL nao configurada.")
    )
    adapter = EolAdapter(client=client)

    with pytest.raises(EolConfigError, match="AUTH_API_BASE_URL"):
        adapter.consultar_servidor("8080640")
