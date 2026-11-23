"""Casos de uso e consultas do domínio de usuários."""

from django.db.models import QuerySet

from apps.core.models import Usuario


class UsuarioService:
    """Consulta usuários locais aplicando filtros de listagem."""

    def listar(
        self,
        *,
        nome_completo: str | None = None,
        rf: str | None = None,
        cargo: int | None = None,
        perfil_acesso: str | None = None,
        email: str | None = None,
    ) -> QuerySet[Usuario]:
        """Lista usuários com os filtros informados combinados por AND."""
        consulta = (
            Usuario.objects.select_related("cargo_permitido")
            .prefetch_related("groups")
            .order_by("nome_completo", "rf", "pk")
        )

        if nome_completo:
            consulta = consulta.filter(
                nome_completo__icontains=nome_completo.strip()
            )
        if rf:
            consulta = consulta.filter(rf=rf.strip())
        if cargo is not None:
            consulta = consulta.filter(cargo_permitido__codigo_cargo=cargo)
        if perfil_acesso:
            consulta = consulta.filter(groups__name=perfil_acesso)
        if email:
            consulta = consulta.filter(email__icontains=email.strip())

        return consulta
