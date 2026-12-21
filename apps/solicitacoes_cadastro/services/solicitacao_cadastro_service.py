"""Casos de uso das solicitações de cadastro de não servidores."""

from __future__ import annotations

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import QuerySet

from apps.core.utils.cpf import normalizar_cpf, validar_cpf
from apps.polos.services.polo_service import PoloService
from apps.solicitacoes_cadastro.constants import MENSAGEM_CPF_JA_EXISTE
from apps.solicitacoes_cadastro.models import SolicitacaoCadastroNaoServidor
from apps.solicitacoes_cadastro.validators import (
    validar_cpf_disponivel,
    validar_perfil_requerido,
    validar_unidade_da_dre,
)


class SolicitacaoCadastroService:
    """Valida os dados com a EOL e registra pedidos de acesso."""

    def __init__(self, polo_service: PoloService | None = None) -> None:
        """Permite substituir a integração EOL em contextos de chamada."""
        self.polo_service = polo_service or PoloService()

    def criar(self, **dados: str) -> SolicitacaoCadastroNaoServidor:
        """Valida os dados e persiste a solicitação pendente."""
        cpf = normalizar_cpf(dados["cpf"])
        validar_cpf(cpf)
        perfil = dados["perfil_requerido"]
        validar_perfil_requerido(perfil)
        validar_cpf_disponivel(cpf)

        unidade = self.polo_service.obter_dados_unidade(
            dados["unidade_codigo"]
        )
        validar_unidade_da_dre(
            unidade,
            codigo_eol=dados["unidade_codigo"],
            codigo_dre=dados["dre_codigo"],
        )

        try:
            with transaction.atomic():
                return SolicitacaoCadastroNaoServidor.objects.create(
                    nome_completo=dados["nome_completo"].strip(),
                    cpf=cpf,
                    email=dados["email"].strip().lower(),
                    dre_codigo=unidade.codigo_dre,
                    dre_nome=unidade.nome_dre,
                    unidade_codigo=unidade.codigo_eol,
                    unidade_nome=unidade.nome,
                    unidade_sigla_tipo_escola=unidade.sigla_tipo_escola,
                    perfil_requerido=perfil,
                    eh_servidor=False,
                )
        except IntegrityError as exc:
            if SolicitacaoCadastroNaoServidor.objects.filter(cpf=cpf).exists():
                raise ValidationError(MENSAGEM_CPF_JA_EXISTE) from exc
            raise

    @staticmethod
    def listar(
        **filtros: object,
    ) -> QuerySet[SolicitacaoCadastroNaoServidor]:
        """Retorna a fila ordenada e aplica os filtros informados."""
        consulta = SolicitacaoCadastroNaoServidor.objects.all()
        mapa_exato = {
            "status": "status",
            "dre_codigo": "dre_codigo",
            "unidade_codigo": "unidade_codigo",
            "data_solicitacao": "criado_em__date",
        }
        for parametro, campo in mapa_exato.items():
            valor = filtros.get(parametro)
            if valor:
                consulta = consulta.filter(**{campo: valor})

        if filtros.get("nome"):
            consulta = consulta.filter(
                nome_completo__icontains=str(filtros["nome"]).strip()
            )

        return consulta

    @transaction.atomic
    def atualizar(
        self,
        solicitacao: SolicitacaoCadastroNaoServidor,
        *,
        perfil_requerido: str,
    ) -> SolicitacaoCadastroNaoServidor:
        """Atualiza somente o perfil requerido da solicitação."""
        solicitacao.refresh_from_db()
        solicitacao.perfil_requerido = perfil_requerido
        solicitacao.save()
        return solicitacao
