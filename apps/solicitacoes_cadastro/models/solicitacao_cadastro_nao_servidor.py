"""Modelos do domínio de solicitações de cadastro."""

from django.db import models

from apps.core.models.modelo_base import ModeloBase
from apps.solicitacoes_cadastro.constants import (
    PerfilSolicitacao,
    StatusSolicitacao,
)
from apps.solicitacoes_cadastro.validators import validar_solicitacao_cadastro


class SolicitacaoCadastroNaoServidor(ModeloBase):
    """Pedido de acesso ao sistema enviado por pessoa não servidora."""

    nome_completo = models.CharField(max_length=255)
    cpf = models.CharField(max_length=11)
    email = models.EmailField(max_length=254)
    dre_codigo = models.CharField(max_length=50)
    dre_nome = models.CharField(max_length=255)
    unidade_codigo = models.CharField(max_length=50)
    unidade_nome = models.CharField(max_length=255)
    unidade_sigla_tipo_escola = models.CharField(
        max_length=50,
        blank=True,
        default="",
    )
    perfil_requerido = models.CharField(
        max_length=32,
        choices=PerfilSolicitacao.choices,
        default=PerfilSolicitacao.USUARIO_UE,
    )
    eh_servidor = models.BooleanField(default=False, editable=False)
    status = models.CharField(
        max_length=32,
        choices=StatusSolicitacao.choices,
        default=StatusSolicitacao.PENDENTE_ANALISE,
    )

    class Meta:
        """Ordena a fila administrativa das solicitações mais recentes."""

        ordering = ("-criado_em", "-pk")
        verbose_name = "solicitação de cadastro de não servidor"
        verbose_name_plural = "solicitações de cadastro de não servidores"
        constraints = (
            models.UniqueConstraint(
                fields=("cpf",),
                name="unico_cpf_solicitacao_nao_servidor",
            ),
        )

    def clean(self) -> None:
        """Executa as validações locais do domínio antes da persistência."""
        super().clean()
        validar_solicitacao_cadastro(self)

    def save(self, *args: object, **kwargs: object) -> None:
        """Valida o estado local antes de salvar o modelo."""
        self.full_clean(validate_constraints=False)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        """Retorna identificação simples para o admin e logs."""
        return f"{self.nome_completo} - {self.get_status_display()}"
