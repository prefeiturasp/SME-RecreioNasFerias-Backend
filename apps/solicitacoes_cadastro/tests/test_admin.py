"""Testes do registro administrativo do domínio."""

from django.contrib import admin

from apps.solicitacoes_cadastro.admin import (
    SolicitacaoCadastroNaoServidorAdmin,
)
from apps.solicitacoes_cadastro.models import SolicitacaoCadastroNaoServidor


def test_modelo_registrado_no_admin():
    assert (
        admin.site._registry[SolicitacaoCadastroNaoServidor].__class__
        is SolicitacaoCadastroNaoServidorAdmin
    )
