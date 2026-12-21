"""Choices do domínio de solicitações de cadastro."""

from django.db import models


class StatusSolicitacao(models.TextChoices):
    """Estados possíveis de uma solicitação de cadastro."""

    PENDENTE_ANALISE = "pendente_analise", "Pendente de análise"


class PerfilSolicitacao(models.TextChoices):
    """Perfis de acesso que podem ser requeridos por não servidores."""

    USUARIO_UE = "USUARIO_UE", "Rede Parceira"
    GESTOR_POLO = "GESTOR_POLO", "Gestor de Polo"


MENSAGEM_FALHA_SOLICITACAO = (
    "Não foi possível enviar sua solicitação. Tente novamente."
)
MENSAGEM_CPF_JA_EXISTE = (
    "Já existe uma conta com este CPF\n"
    "Caso não lembre sua senha, retorne a etapa anterior e clique em "
    "“Esqueci minha senha.”"
)
