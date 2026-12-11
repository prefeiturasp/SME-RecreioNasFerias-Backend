"""Inclui a flag de login e marca a whitelist legada como permitida."""

from django.db import migrations, models


def marcar_cargos_legados_como_permitidos(apps, schema_editor) -> None:
    """Liga a flag de login em todos os cargos já cadastrados."""
    cargo_permitido_model = apps.get_model("core", "CargoPermitido")
    cargo_permitido_model.objects.all().update(
        eh_cargo_permitido_para_login=True,
    )


class Migration(migrations.Migration):
    """Adiciona `eh_cargo_permitido_para_login` e trata o legado."""

    dependencies = [
        ("core", "0008_usuario_unidade_lotacao"),
    ]

    operations = [
        migrations.AddField(
            model_name="cargopermitido",
            name="eh_cargo_permitido_para_login",
            field=models.BooleanField(
                default=True,
                verbose_name="Permitido para login",
            ),
        ),
        migrations.RunPython(
            marcar_cargos_legados_como_permitidos,
            migrations.RunPython.noop,
        ),
    ]
