"""Configuração do app de solicitações de cadastro."""

from django.apps import AppConfig


class SolicitacoesCadastroConfig(AppConfig):
    """Registra o domínio de solicitações de cadastro."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.solicitacoes_cadastro"
    label = "solicitacoes_cadastro"
    verbose_name = "Solicitações de cadastro"
