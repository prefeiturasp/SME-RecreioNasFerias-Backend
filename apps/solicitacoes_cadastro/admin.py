"""Admin de solicitações de cadastro."""

from django.contrib import admin

from apps.solicitacoes_cadastro.models import SolicitacaoCadastroNaoServidor


@admin.register(SolicitacaoCadastroNaoServidor)
class SolicitacaoCadastroNaoServidorAdmin(admin.ModelAdmin):
    """Apresenta solicitações pendentes para consulta administrativa."""

    list_display = (
        "nome_completo",
        "cpf",
        "email",
        "perfil_requerido",
        "status",
        "unidade_sigla_tipo_escola",
        "criado_em",
    )
    list_filter = ("status", "perfil_requerido", "dre_codigo")
    search_fields = (
        "nome_completo",
        "cpf",
        "email",
        "unidade_nome",
        "unidade_codigo",
    )
    readonly_fields = (
        "uuid",
        "nome_completo",
        "cpf",
        "email",
        "dre_codigo",
        "dre_nome",
        "unidade_codigo",
        "unidade_nome",
        "unidade_sigla_tipo_escola",
        "perfil_requerido",
        "status",
        "criado_em",
        "atualizado_em",
        "eh_servidor",
    )
