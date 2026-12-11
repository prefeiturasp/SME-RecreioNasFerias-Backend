from django.contrib import admin
from .models import Usuario, CargoPermitido, LogLogin

@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ("uuid", "rf", "nome_completo", "email", "cpf")
    search_fields = ("rf", "nome_completo", "cpf")
    list_filter = ("groups",)

admin.site.register(CargoPermitido)

admin.site.register(LogLogin)
