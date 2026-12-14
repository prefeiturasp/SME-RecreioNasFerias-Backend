"""Configuração do domínio de inscrições."""

from django.apps import AppConfig


class InscricoesConfig(AppConfig):
    """Define a configuração padrão do domínio."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.inscricoes"
    label = "inscricoes"
    verbose_name = "Inscrições"
    
    def ready(self):
        from auditlog.registry import auditlog

        import apps.core.services.auditoria_service  # noqa: F401
        from apps.inscricoes.models import Inscricao

        if not auditlog.contains(Inscricao):
            auditlog.register(Inscricao)
