"""Client HTTP da SME Integração/EOL.

Encapsula as chamadas de rede dos endpoints de escolas e consultas da EOL:

- ``GET /api/tiposEscolas``
- ``GET /api/DREs``
- ``GET /api/DREs/{codigo_dre}/unidades/codigo-integracao``
- ``GET /api/escolas/todas-unidades``
- ``GET /api/escolas/dados/{eol}``
- ``GET /api/escolas/{eol}/funcionarios/cargos/{codigo}``
- ``GET /api/alunos/alunos?codigosAluno={codigo}``
- ``GET /api/alunos/responsaveis/{cpf}``
- ``GET /api/alunos/{codigo}/informacoes``
- ``GET /api/turmas/{codigo}/dados``
- ``GET /api/funcionarios/DadosSigpae/{codigoRf}``
"""

from __future__ import annotations

from typing import Any, Protocol, cast
from urllib.parse import quote

import requests
from django.conf import settings

from apps.integracoes.eol.exceptions import (
    EolConfigError,
    EolContratoError,
    EolIndisponivelError,
)


class RequestSession(Protocol):
    """Protocolo mínimo da sessão HTTP usada pelo client."""

    def request(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> ResponseLike:
        """Executa uma requisição HTTP e retorna um response compatível."""


class ResponseLike(Protocol):
    """Protocolo mínimo da resposta HTTP usada pelo client."""

    status_code: int
    text: str
    content: bytes

    def json(self) -> object:
        """Retorna o payload JSON bruto da resposta."""


class EolClient:
    """Encapsula chamadas HTTP da SME Integração/EOL."""

    def __init__(self, session: RequestSession | None = None) -> None:
        """Inicializa o client com uma sessão HTTP reutilizável."""
        self.session: RequestSession = session or cast(
            RequestSession,
            requests.Session(),
        )

    def listar_tipos_escola(self) -> list[dict[str, Any]]:
        """Consulta o catálogo bruto de tipos de escola.

        Returns:
            Lista bruta de tipos de escola retornada pela integração.

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()

        url = f"{settings.AUTH_API_BASE_URL}/api/escolas/tiposEscolas"
        response = self._requisicao("GET", url)
        self._garantir_sucesso_http(response, "listar tipos de escola")

        dados = self._parse_json(response)
        if not isinstance(dados, list):
            raise EolContratoError(
                "Resposta de tipos de escola em formato inesperado."
            )

        tipos: list[dict[str, Any]] = []
        siglas_vistas: set[object] = set()
        for item in dados:
            if not isinstance(item, dict):
                continue

            sigla = item.get("descricaoSigla")
            if sigla is not None:
                if sigla in siglas_vistas:
                    continue
                siglas_vistas.add(sigla)
            tipos.append(item)

        return tipos

    def listar_dres(self) -> list[dict[str, Any]]:
        """Consulta o catálogo bruto de Diretorias Regionais de Educação.

        Returns:
            Lista bruta de DREs retornada pela integração.

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()

        url = f"{settings.AUTH_API_BASE_URL}/api/DREs"
        response = self._requisicao("GET", url)
        self._garantir_sucesso_http(response, "listar DREs")

        dados = self._parse_json(response)
        if not isinstance(dados, list):
            raise EolContratoError("Resposta de DREs em formato inesperado.")
        return [item for item in dados if isinstance(item, dict)]

    def listar_todas_unidades(self) -> list[dict[str, Any]]:
        """Consulta o catálogo bruto de unidades escolares.

        Returns:
            Lista bruta de unidades retornada pela integração externa.

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()

        url = f"{settings.AUTH_API_BASE_URL}/api/escolas/todas-unidades"
        response = self._requisicao("GET", url)
        self._garantir_sucesso_http(response, "listar unidades")

        dados = self._parse_json(response)
        if not isinstance(dados, list):
            raise EolContratoError(
                "Resposta de unidades em formato inesperado."
            )
        return [item for item in dados if isinstance(item, dict)]

    def listar_unidades_por_dre(
        self,
        codigo_dre: str,
    ) -> list[dict[str, Any]]:
        """Consulta as unidades vinculadas a uma DRE no CoreSSO."""
        self._validar_configuracao()

        codigo = str(codigo_dre).strip()
        """Foi escolhido esse endpoint por questões de performance."""
        url = (
            f"{settings.AUTH_API_BASE_URL}/api/DREs/"
            f"{quote(codigo, safe='')}/unidades/codigo-integracao"
        )
        response = self._requisicao("GET", url)
        self._garantir_sucesso_http(
            response,
            f"listar unidades da DRE {codigo}",
        )

        dados = self._parse_json(response)
        if not isinstance(dados, list):
            raise EolContratoError(
                f"Unidades da DRE {codigo} em formato inesperado."
            )
        return [item for item in dados if isinstance(item, dict)]

    def obter_dados_unidade(self, codigo_eol: str) -> dict[str, Any] | None:
        """Consulta os dados detalhados de uma unidade pelo código EOL.

        Args:
            codigo_eol: Código EOL da escola.

        Returns:
            Payload bruto de dados ou ``None`` quando a unidade não é
            encontrada (HTTP 404).

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()

        codigo = str(codigo_eol).strip()
        url = f"{settings.AUTH_API_BASE_URL}/api/escolas/dados/{codigo}"
        response = self._requisicao("GET", url)

        if response.status_code == 404:
            return None
        self._garantir_sucesso_http(
            response, f"obter dados da unidade {codigo}"
        )

        dados = self._parse_json(response)
        if not isinstance(dados, dict):
            raise EolContratoError(
                f"Dados da unidade {codigo} em formato inesperado."
            )
        return dados

    def obter_funcionarios_por_cargo(
        self,
        codigo_eol: str,
        codigo_cargo: int,
    ) -> list[dict[str, Any]]:
        """Consulta os funcionários da unidade por código de cargo.

        Args:
            codigo_eol: Código EOL da escola.
            codigo_cargo: Código do cargo consultado (ex.: diretor de escola).

        Returns:
            Lista bruta de funcionários ou lista vazia quando a unidade não
            possuir funcionários no cargo (HTTP 204/404 ou corpo vazio).

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()

        codigo = str(codigo_eol).strip()
        url = (
            f"{settings.AUTH_API_BASE_URL}/api/escolas/{codigo}/"
            f"funcionarios/cargos/{codigo_cargo}"
        )
        response = self._requisicao("GET", url)

        if response.status_code in (204, 404):
            return []
        self._garantir_sucesso_http(
            response, f"obter diretor da unidade {codigo}"
        )

        if not response.content:
            return []

        dados = self._parse_json(response)
        if not isinstance(dados, list):
            raise EolContratoError(
                f"Cargo da unidade {codigo} em formato inesperado."
            )
        return [item for item in dados if isinstance(item, dict)]

    def listar_alunos(self, codigo_eol: str) -> list[dict[str, Any]]:
        """Consulta o aluno bruto pelo código EOL.

        Args:
            codigo_eol: Código EOL do aluno.

        Returns:
            Lista bruta retornada pela integração. Lista vazia significa
            que o código não foi encontrado.

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()

        codigo = str(codigo_eol).strip()
        url = (
            f"{settings.AUTH_API_BASE_URL}/api/alunos/alunos"
            f"?codigosAluno={codigo}"
        )

        response = self._requisicao("GET", url)
        self._garantir_sucesso_http(response, f"listar aluno {codigo}")

        dados = self._parse_json(response)
        if not isinstance(dados, list):
            raise EolContratoError(f"Aluno {codigo} em formato inesperado.")
        return [item for item in dados if isinstance(item, dict)]

    def listar_alunos_por_cpf_responsavel(
        self,
        cpf: str,
    ) -> list[dict[str, Any]]:
        """Consulta alunos brutos pelo CPF do responsável.

        Args:
            cpf: CPF do responsável. A máscara é descartada; só os dígitos
                entram na URL.

        Returns:
            Lista bruta retornada pela integração. Lista vazia significa
            que o CPF não foi encontrado. HTTP 404 também vira lista vazia.

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx,
                exceto o 404.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()

        digitos = "".join(
            caractere for caractere in str(cpf) if caractere.isdigit()
        )
        url = (
            f"{settings.AUTH_API_BASE_URL}"
            f"/api/alunos/responsaveis/{digitos}"
        )
        response = self._requisicao("GET", url)
        if response.status_code == 404:
            return []
        self._garantir_sucesso_http(
            response,
            "listar alunos do responsável",
        )

        dados = self._parse_json(response)
        if not isinstance(dados, list):
            raise EolContratoError(
                "Resposta de alunos do responsável em formato inesperado."
            )
        return [item for item in dados if isinstance(item, dict)]

    def obter_informacoes_aluno(
        self,
        codigo_aluno: str,
    ) -> dict[str, Any] | None:
        """Consulta a ficha bruta do aluno pelo código.

        Args:
            codigo_aluno: Código EOL do aluno.

        Returns:
            Payload bruto ou ``None`` quando a ficha não existe (HTTP 404).

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()
        codigo = str(codigo_aluno).strip()
        url = f"{settings.AUTH_API_BASE_URL}/api/alunos/{codigo}/informacoes"
        response = self._requisicao("GET", url)
        if response.status_code == 404:
            return None
        self._garantir_sucesso_http(
            response, f"obter informações do aluno {codigo}"
        )
        dados = self._parse_json(response)
        if not isinstance(dados, dict):
            raise EolContratoError(
                f"Informações do aluno {codigo} em formato inesperado."
            )
        return dados

    def obter_dados_turma(
        self,
        codigo_turma: int | str,
    ) -> dict[str, Any] | None:
        """Consulta os dados brutos de uma turma pelo código.

        Args:
            codigo_turma: Código da turma vindo da lista de alunos.

        Returns:
            Payload bruto ou ``None`` quando a turma não existe (HTTP 404).

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()
        codigo = str(codigo_turma).strip()
        url = f"{settings.AUTH_API_BASE_URL}/api/turmas/{codigo}/dados"
        response = self._requisicao("GET", url)
        if response.status_code == 404:
            return None
        self._garantir_sucesso_http(response, f"obter dados da turma {codigo}")
        dados = self._parse_json(response)
        if not isinstance(dados, dict):
            raise EolContratoError(
                f"Dados da turma {codigo} em formato inesperado."
            )
        return dados

    def obter_dados_servidor(
        self,
        codigo_rf: str,
    ) -> dict[str, Any] | None:
        """Consulta os dados brutos do servidor pelo registro funcional.

        Args:
            codigo_rf: Registro funcional do servidor.

        Returns:
            Payload bruto ou ``None`` quando o servidor não existe
            (HTTP 204/404/601 ou corpo vazio). O 601 traz a frase de
            ausência de informação na base para o RF informado.
        """
        self._validar_configuracao()
        codigo = str(codigo_rf).strip()
        url = (
            f"{settings.AUTH_API_BASE_URL}"
            f"/api/funcionarios/DadosSigpae/{codigo}"
        )
        response = self._requisicao("GET", url)
        if response.status_code in (204, 404, 601):
            return None
        self._garantir_sucesso_http(
            response,
            f"obter dados do servidor {codigo}",
        )
        if not response.content:
            return None
        dados = self._parse_json(response)
        if not isinstance(dados, dict):
            raise EolContratoError(
                f"Dados do servidor {codigo} em formato inesperado."
            )
        return dados

    def obter_cargos(self) -> list[dict[str, Any]]:
        """Consulta todos os cargos.

        Returns:
            Lista bruta retornada pela integração.

        Raises:
            EolConfigError: Quando a configuração obrigatória estiver ausente.
            EolIndisponivelError: Quando houver erro de rede ou HTTP 4xx/5xx.
            EolContratoError: Quando a resposta não seguir o contrato esperado.
        """
        self._validar_configuracao()
        url = f"{settings.AUTH_API_BASE_URL}/api/cargos"
        response = self._requisicao("GET", url)

        self._garantir_sucesso_http(response, "obter cargos")
        dados = self._parse_json(response)
        if not isinstance(dados, list):
            raise EolContratoError("Cargos em formato inesperado.")
        return [item for item in dados if isinstance(item, dict)]

    def _requisicao(self, metodo: str, url: str) -> ResponseLike:
        """Executa a requisição HTTP tratando falhas de rede."""
        try:
            return self.session.request(
                metodo,
                url,
                headers=self._cabecalhos(),
                timeout=self._timeout(),
            )
        except requests.RequestException as exc:
            raise EolIndisponivelError() from exc

    def _garantir_sucesso_http(
        self,
        response: ResponseLike,
        contexto: str,
    ) -> None:
        """Levanta erro de indisponibilidade quando o status não é 2xx."""
        if response.status_code < 400:
            return
        raise EolIndisponivelError(
            self._extrair_mensagem_erro(response, contexto),
            status_code=response.status_code,
        )

    @staticmethod
    def _parse_json(response: ResponseLike) -> object:
        """Extrai o JSON da resposta ou levanta erro de contrato."""
        try:
            return response.json()
        except ValueError as exc:
            raise EolContratoError() from exc

    @staticmethod
    def _cabecalhos() -> dict[str, str]:
        """Monta os headers obrigatórios da SME Integração/EOL."""
        return {"x-api-eol-key": settings.AUTH_API_EOL_KEY}

    @staticmethod
    def _timeout() -> tuple[int, int]:
        """Retorna o timeout de conexão e leitura da integração."""
        return (
            settings.AUTH_API_CONNECT_TIMEOUT_SECONDS,
            settings.AUTH_API_TIMEOUT_SECONDS,
        )

    @staticmethod
    def _validar_configuracao() -> None:
        """Valida a configuração mínima para consultar a SME Integração."""
        if not settings.AUTH_API_BASE_URL:
            raise EolConfigError("AUTH_API_BASE_URL nao configurada.")
        if not settings.AUTH_API_EOL_KEY:
            raise EolConfigError("AUTH_API_EOL_KEY nao configurada.")

    @staticmethod
    def _extrair_mensagem_erro(
        response: ResponseLike,
        contexto: str,
    ) -> str:
        """Extrai uma mensagem legível de erro da resposta HTTP."""
        try:
            dados = response.json()
        except ValueError:
            return EolClient._texto_ou_padrao(response.text, contexto)

        if isinstance(dados, str):
            mensagem = EolClient._texto_valido(dados)
            if mensagem:
                return mensagem

        if isinstance(dados, dict):
            mensagem = EolClient._buscar_mensagem(dados)
            if mensagem:
                return mensagem

        return f"Falha ao {contexto}."

    @staticmethod
    def _buscar_mensagem(dados: dict[str, Any]) -> str | None:
        """Procura a primeira mensagem útil dentro do dicionário de erro."""
        for chave in (
            "mensagem",
            "message",
            "detail",
            "erro",
            "error",
            "title",
        ):
            mensagem = EolClient._texto_valido(dados.get(chave))
            if mensagem:
                return mensagem

        for valor in dados.values():
            mensagem = EolClient._texto_valido(valor)
            if mensagem:
                return mensagem
        return None

    @staticmethod
    def _texto_valido(valor: object) -> str | None:
        """Retorna o texto do valor quando houver conteúdo útil."""
        if isinstance(valor, str) and valor.strip():
            return valor.strip()
        return None

    @staticmethod
    def _texto_ou_padrao(texto: str, contexto: str) -> str:
        """Retorna o texto informado ou a mensagem padrão quando vazio."""
        return texto.strip() or f"Falha ao {contexto}."
