"""Validações de domínio para solicitações de não servidores."""

from django.core.exceptions import ValidationError

from apps.core.models import Usuario
from apps.core.utils.cpf import normalizar_cpf, validar_cpf
from apps.integracoes.eol.port import DadosUnidadeEol
from apps.solicitacoes_cadastro.constants import (
    MENSAGEM_CPF_JA_EXISTE,
    MENSAGEM_FALHA_SOLICITACAO,
    PerfilSolicitacao,
)


def validar_cpf_disponivel(
    cpf: str,
    solicitacao: object | None = None,
) -> None:
    """Impede CPF já cadastrado em usuário ou solicitação anterior."""
    from apps.solicitacoes_cadastro.models import (
        SolicitacaoCadastroNaoServidor,
    )

    cpfs_existentes = Usuario.objects.exclude(cpf="").values_list(
        "cpf", flat=True
    )
    cpf_em_usuarios = any(
        normalizar_cpf(existente) == cpf for existente in cpfs_existentes
    )
    solicitacoes = SolicitacaoCadastroNaoServidor.objects.exclude(cpf="")
    if getattr(solicitacao, "pk", None):
        solicitacoes = solicitacoes.exclude(pk=solicitacao.pk)
    cpfs_solicitados = solicitacoes.values_list("cpf", flat=True)
    cpf_em_solicitacoes = any(
        normalizar_cpf(existente) == cpf for existente in cpfs_solicitados
    )
    if cpf_em_usuarios or cpf_em_solicitacoes:
        raise ValidationError(MENSAGEM_CPF_JA_EXISTE)


def validar_perfil_requerido(perfil: str) -> None:
    """Limita os perfis solicitáveis a Usuário UE e Gestor de Polo."""
    if perfil not in PerfilSolicitacao.values:
        raise ValidationError("Perfil de acesso inválido.")


def validar_unidade_da_dre(
    unidade: DadosUnidadeEol | None,
    *,
    codigo_eol: str,
    codigo_dre: str,
) -> None:
    """Confere se os dados EOL correspondem à unidade e DRE informadas."""
    if (
        unidade is None
        or unidade.codigo_eol != codigo_eol
        or unidade.codigo_dre != codigo_dre
    ):
        raise ValidationError(MENSAGEM_FALHA_SOLICITACAO)


def validar_solicitacao_cadastro(solicitacao: object) -> None:
    """Agrega as regras locais que devem valer em toda gravação do modelo."""
    cpf = getattr(solicitacao, "cpf", "")
    erros: dict[str, list[str]] = {}
    validadores = (
        ("cpf", lambda: validar_cpf(cpf)),
        (
            "cpf",
            lambda: validar_cpf_disponivel(cpf, solicitacao),
        ),
    )

    for campo, validador in validadores:
        try:
            validador()
        except ValidationError as exc:
            erros.setdefault(campo, []).extend(exc.messages)

        if erros:
            raise ValidationError(erros)
