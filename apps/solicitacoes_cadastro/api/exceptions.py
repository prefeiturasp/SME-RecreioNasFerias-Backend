"""Exceções HTTP do envio de solicitações de cadastro."""

from rest_framework import status
from rest_framework.exceptions import APIException

from apps.solicitacoes_cadastro.constants import MENSAGEM_FALHA_SOLICITACAO


class FalhaIntegracaoSolicitacao(APIException):
    """Representa indisponibilidade da integração EOL no endpoint.

    A mensagem pública segue o contrato genérico do envio.
    """

    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = MENSAGEM_FALHA_SOLICITACAO
    default_code = "falha_integracao_solicitacao"


class FalhaInternaSolicitacao(APIException):
    """Oculta detalhes internos quando o envio não pode ser persistido."""

    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    default_detail = MENSAGEM_FALHA_SOLICITACAO
    default_code = "falha_interna_solicitacao"
