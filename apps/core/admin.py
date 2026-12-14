"""Configuração dos modelos de identidade no Django Admin."""

from django.contrib import admin

from apps.core.models import CargoPermitido, LogLogin, Usuario


@admin.register(CargoPermitido)
class CargoPermitidoAdmin(admin.ModelAdmin):
    """Apresenta e filtra cargos no painel administrativo."""

    list_display = (
        "codigo_cargo",
        "descricao_cargo",
        "eh_cargo_permitido_para_login",
    )
    list_filter = ("eh_cargo_permitido_para_login",)
    search_fields = ("descricao_cargo",)


@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ("uuid", "rf", "nome_completo", "email", "cpf")
    search_fields = ("rf", "nome_completo", "cpf")
    list_filter = ("groups",)

admin.site.register(LogLogin)
