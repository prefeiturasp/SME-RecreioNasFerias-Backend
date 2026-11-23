"""Casos de uso do catálogo de cargos de usuários."""

from typing import Any

from apps.integracoes.eol.adapter import EolAdapter
from apps.integracoes.eol.port import EolPort


class CargoService:
    """Consulta o catálogo de cargos pela integração EOL."""

    def __init__(self, eol: EolPort | None = None) -> None:
        """Inicializa o serviço com a porta de integração opcional."""
        self._eol = eol

    @property
    def eol(self) -> EolPort:
        """Cria o adaptador EOL apenas quando a consulta é necessária."""
        if self._eol is None:
            self._eol = EolAdapter()
        return self._eol

    def listar_cargos(self) -> list[dict[str, Any]] | None:
        """Retorna o catálogo bruto ou ``None`` quando não houver cargos."""
        return self.eol.listar_cargos()
