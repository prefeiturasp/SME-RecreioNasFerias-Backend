"""Constantes compartilhadas do app `core`."""
from django.db import models


class TipoOperacaoAuditoria(models.TextChoices):
    INCLUSAO = "INCLUSAO", "Inclusão"
    ALTERACAO = "ALTERACAO", "Alteração"
    CANCELAMENTO = "CANCELAMENTO", "Cancelamento"
    REATIVACAO = "REATIVACAO", "Reativação"
    EXCLUSAO = "EXCLUSAO", "Exclusão"