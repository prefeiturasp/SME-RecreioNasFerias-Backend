"""Casos de uso e consultas do domínio de usuários."""

from __future__ import annotations

import logging

from django.conf import settings
from dataclasses import dataclass

from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import QuerySet

from apps.core.models import CargoPermitido, Usuario
from apps.core.permission_catalog import PERFIS
from apps.core.validators import (
    MENSAGEM_SERVIDOR_DUPLICADO,
    validar_codigo_cargo_filtro,
    validar_rf_informado,
    validar_servidor_nao_cadastrado,
    validar_tipo_perfil,
)
from apps.integracoes.eol.adapter import EolAdapter
from apps.integracoes.eol.port import EolPort, ServidorEol
from apps.core.services.envia_email_service import EnviaEmailService

logger = logging.getLogger(__name__)

@dataclass(frozen=True, slots=True)
class ServidorConsultado:
    """Dados do servidor localizado na EOL para o cadastro."""

    rf: str
    nome_completo: str
    unidade_lotacao: str
    codigo_cargo: int | None
    descricao_cargo: str | None
    email: str
    cpf: str


def _normalizar(valor: str | None) -> str:
    """Remove espaços nas bordas, tratando valores ausentes como vazios."""
    return (valor or "").strip()


class UsuarioService:
    """Consulta a EOL, lista usuários locais e cadastra um servidor."""

    def __init__(self, eol: EolPort | None = None) -> None:
        """Inicializa o serviço com a porta de integração opcional."""
        self._eol = eol

    @property
    def eol(self) -> EolPort:
        """Cria o adaptador EOL apenas quando a consulta é necessária."""
        if self._eol is None:
            self._eol = EolAdapter()
        return self._eol

    def listar(
        self,
        *,
        nome_completo: str | None = None,
        rf: str | None = None,
        cargo: str | int | None = None,
        perfil_acesso: str | None = None,
        email: str | None = None,
        unidade_lotacao: str | None = None,
        status: str | None = None,
    ) -> QuerySet[Usuario]:
        """Lista usuários com os filtros informados combinados por AND."""
        consulta = (
            Usuario.objects.select_related("cargo_permitido")
            .prefetch_related("groups")
            .order_by("nome_completo", "rf", "pk")
        )

        nome_completo = _normalizar(nome_completo)
        if nome_completo:
            consulta = consulta.filter(nome_completo__icontains=nome_completo)
        rf = _normalizar(rf)
        if rf:
            consulta = consulta.filter(rf=rf)
        codigo_cargo = validar_codigo_cargo_filtro(cargo)
        if codigo_cargo is not None:
            consulta = consulta.filter(
                cargo_permitido__codigo_cargo=codigo_cargo
            )
        perfil_acesso = _normalizar(perfil_acesso)
        if perfil_acesso:
            consulta = consulta.filter(groups__name=perfil_acesso)
        email = _normalizar(email)
        if email:
            consulta = consulta.filter(email__icontains=email)
        unidade_lotacao = _normalizar(unidade_lotacao)
        if unidade_lotacao:
            consulta = consulta.filter(
                unidade_lotacao__icontains=unidade_lotacao
            )
        status = _normalizar(status)
        if status:
            consulta = consulta.filter(is_active=status.lower() == "ativo")
        return consulta

    @staticmethod
    def alterar_status(usuario: Usuario) -> None:
        """Altera o status do usuário para ativo/inativo."""
        usuario.is_active = not usuario.is_active
        usuario.save(update_fields=["is_active", "atualizado_em"])

    def consultar_por_rf(self, rf: str | None) -> ServidorConsultado:
        """Recupera na EOL o servidor do RF informado."""
        rf_informado = validar_rf_informado(rf)
        servidor = self.eol.consultar_servidor(rf_informado)
        return self._montar_consulta(rf_informado, servidor)

    def criar(self, *, rf: str | None, tipo_perfil: str | None) -> Usuario:
        """Cadastra o servidor localizado na EOL no perfil informado."""
        codigo_perfil = validar_tipo_perfil(tipo_perfil)
        grupo = Group.objects.get(name=codigo_perfil)
        rf_informado = validar_rf_informado(rf)
        validar_servidor_nao_cadastrado(rf_informado)
        consulta = self.consultar_por_rf(rf_informado)

        if consulta.email == '' or consulta.email is None:
            logger.error("O servidor não possui e-mail cadastrado.")
            raise ValidationError({"email": "O servidor não possui e-mail cadastrado."})

        usuario = Usuario(
            username=rf_informado,
            rf=rf_informado,
            nome_completo=consulta.nome_completo,
            email=consulta.email,
            cpf=consulta.cpf,
            unidade_lotacao=consulta.unidade_lotacao,
            cargo_permitido=self._obter_cargo_permitido(
                consulta.codigo_cargo,
                consulta.descricao_cargo,
            ),
            is_active=True,
        )
        usuario.set_unusable_password()

        try:
            with transaction.atomic():
                usuario.save()
                usuario.groups.add(grupo)

        except IntegrityError as exc:
            raise ValidationError({"rf": MENSAGEM_SERVIDOR_DUPLICADO}) from exc

        link_acesso = f"{settings.FRONTEND_URL}"
        logger.info(f"Link de acesso gerado: {link_acesso}")

        try:
            EnviaEmailService.enviar(
                destinatario=usuario.email,
                assunto=(
                    "Acesso concedido ao sistema Recreio nas Férias"
                ),
                template_html=(
                    "emails/acesso_concedido.html"
                ),
                contexto={
                    "nome_servidor": usuario.nome_completo,
                    "link_acesso": link_acesso,
                },
            )
        except Exception:
            logger.exception(
                "Falha ao enviar e-mail de acesso para o usuário %s; "
                "Porém o cadastro foi realizado.",
                usuario.pk,
            )

        return (
            Usuario.objects.select_related("cargo_permitido")
            .prefetch_related("groups")
            .get(pk=usuario.pk)
        )

    def atualizar(
        self, usuario: Usuario, *, tipo_perfil: str | None = None
    ) -> Usuario:
        """Substitui o perfil de acesso do servidor."""
        codigo_perfil = validar_tipo_perfil(tipo_perfil)
        grupo = Group.objects.get(name=codigo_perfil)
        codigos_perfis = [perfil["codigo"] for perfil in PERFIS]

        with transaction.atomic():
            usuario = Usuario.objects.select_for_update().get(pk=usuario.pk)
            perfis_anteriores = usuario.groups.filter(
                name__in=codigos_perfis
            ).exclude(pk=grupo.pk)
            usuario.groups.remove(*perfis_anteriores)
            usuario.groups.add(grupo)

        return usuario

    @staticmethod
    def _montar_consulta(
        rf_informado: str,
        servidor: ServidorEol,
    ) -> ServidorConsultado:
        """Usa o primeiro cargo como lotação e cargo exibidos."""
        cargo = servidor.cargos[0] if servidor.cargos else None
        return ServidorConsultado(
            rf=servidor.rf or rf_informado,
            nome_completo=servidor.nome,
            unidade_lotacao=cargo.descricao_unidade if cargo else "",
            codigo_cargo=cargo.codigo_cargo if cargo else None,
            descricao_cargo=cargo.descricao_cargo if cargo else None,
            email=servidor.email,
            cpf=servidor.cpf,
        )

    @staticmethod
    def _obter_cargo_permitido(
        codigo_cargo: int | None,
        descricao_cargo: str | None = None,
    ) -> CargoPermitido | None:
        """Devolve o cargo local; código novo entra sem permissão de login."""
        if not codigo_cargo:
            return None
        cargo, _criado = CargoPermitido.objects.get_or_create(
            codigo_cargo=codigo_cargo,
            defaults={
                "descricao_cargo": descricao_cargo or "",
                "eh_cargo_permitido_para_login": False,
            },
        )
        return cargo
