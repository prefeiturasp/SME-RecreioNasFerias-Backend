"""Paginação da consulta de inscrições."""

from apps.core.utils.paginacao_customizada import PaginacaoCustomizada


class PaginacaoConsultaInscricoes(PaginacaoCustomizada):
    """Suprime os links em buscas por CPF.

    Os links padrão repetem os CPFs pesquisados. Omitir apenas os CPFs
    mudaria a busca ao seguir o link. A tela envia a página com os filtros.
    """

    def _tem_filtro_cpf(self) -> bool:
        request = self.request
        if request is None:
            return False
        parametros = request.query_params
        return any(parametros.getlist("cpf")) or any(
            parametros.getlist("cpf_participante")
        )

    def get_next_link(self) -> str | None:
        """Retorna o próximo link, quando disponível."""
        if self._tem_filtro_cpf():
            return None
        return super().get_next_link()

    def get_previous_link(self) -> str | None:
        """Retorna o link anterior, quando disponível."""
        if self._tem_filtro_cpf():
            return None
        return super().get_previous_link()

    def to_html(self) -> str:
        """Renderiza os controles da API navegável, quando disponíveis."""
        if self._tem_filtro_cpf():
            return ""
        return super().to_html()
