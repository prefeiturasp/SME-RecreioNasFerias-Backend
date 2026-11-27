"""Casos de uso e consultas do domínio de inscrições."""

from __future__ import annotations

from typing import Any

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import QuerySet, Value
from django.db.models.functions import Replace
from django.utils import timezone

from apps.core.utils.cpf import formatar_cpf
from apps.definicoes_polos.constants import TipoPolo
from apps.edicoes.constants import StatusEdicao
from apps.edicoes.services.edicao_service import EdicaoService
from apps.inscricoes.constants import StatusInscricao
from apps.inscricoes.exceptions import InscricaoExistenteError
from apps.inscricoes.models import Inscricao
from apps.inscricoes.validators import (
    MENSAGEM_CODIGO_EOL_OBRIGATORIO,
    MENSAGEM_CPF_NAO_ENCONTRADO,
    MENSAGEM_CPF_OBRIGATORIO,
    MENSAGEM_EOL_NAO_ENCONTRADO,
    MENSAGEM_INSCRICAO_EOL_EXISTENTE,
)
from apps.integracoes.eol.adapter import EolAdapter
from apps.integracoes.eol.port import EolPort, ParticipanteRedeEol
from apps.polos.constants import StatusPolo
from apps.polos.models import Polo


class InscricaoService:
    """Orquestra cadastro, edição, cancelamento e consultas de inscrições."""

    def __init__(self, eol: EolPort | None = None) -> None:
        """Inicializa o serviço adiando a criação da integração EOL."""
        self._eol = eol

    @property
    def eol(self) -> EolPort:
        """Cria a integração EOL apenas quando ela é efetivamente usada."""
        if self._eol is None:
            self._eol = EolAdapter()
        return self._eol

    def consultar_participante_por_eol(
        self,
        codigo_eol: str | None,
        inscricao_uuid: str | None = None,
    ) -> ParticipanteRedeEol:
        """Consulta o participante da rede pelo código EOL.

        Args:
            codigo_eol: Código informado na busca. Vazio não chama a SME.
            inscricao_uuid: Inscrição em edição. Não conta como duplicata.

        Returns:
            Participante enriquecido.

        Raises:
            ValidationError: Quando o código está vazio ou a SME devolve
                lista vazia.
            InscricaoExistenteError: Quando outra inscrição da edição
                vigente já usa o código.
        """
        codigo = (codigo_eol or "").strip()
        if not codigo:
            raise ValidationError(
                {"codigo_eol": MENSAGEM_CODIGO_EOL_OBRIGATORIO}
            )
        if self.existe_inscricao_por_codigo_eol(codigo, inscricao_uuid):
            raise InscricaoExistenteError(MENSAGEM_INSCRICAO_EOL_EXISTENTE)
        participante = self.eol.consultar_participante(codigo)
        if participante is None:
            raise ValidationError({"codigo_eol": MENSAGEM_EOL_NAO_ENCONTRADO})
        return participante

    def consultar_participante_por_cpf(
        self,
        cpf: str | None,
    ) -> ParticipanteRedeEol:
        """Consulta o participante da rede pelo CPF do responsável.

        Args:
            cpf: CPF informado na busca. Vazio não chama a SME.

        Returns:
            Participante enriquecido.

        Raises:
            ValidationError: Quando o CPF está vazio ou a SME devolve
                lista vazia.
        """
        documento = (cpf or "").strip()
        if not documento:
            raise ValidationError({"cpf": MENSAGEM_CPF_OBRIGATORIO})
        participante = self.eol.consultar_participante_por_cpf(documento)
        if participante is None:
            raise ValidationError({"cpf": MENSAGEM_CPF_NAO_ENCONTRADO})
        return participante

    def listar(self, **filtros: object) -> QuerySet[Inscricao]:
        """Lista inscrições aplicando os filtros da tela de listagem."""
        consulta = Inscricao.objects.select_related("polo", "edicao")
        mapa_exato = {
            "tipo_estudante": "tipo_estudante",
            "grupo": "grupo",
            "status": "status",
            "polo": "polo__uuid",
        }
        for parametro, campo in mapa_exato.items():
            valor = filtros.get(parametro)
            if valor:
                consulta = consulta.filter(**{campo: valor})
        if filtros.get("codigo_eol"):
            valor = str(filtros["codigo_eol"]).strip()
            consulta = consulta.filter(codigo_eol__icontains=valor)
        cpf_responsavel = str(filtros.get("cpf") or "").strip()
        if cpf_responsavel:
            cpf_busca = cpf_responsavel.replace(".", "").replace("-", "")
            if not cpf_busca:
                return consulta.none()
            # A busca parcial deve encontrar trechos separados pela máscara.
            consulta = consulta.alias(
                cpf_sem_pontuacao=Replace(
                    Replace("cpf", Value(".")), Value("-")
                )
            ).filter(cpf_sem_pontuacao__icontains=cpf_busca)
        cpf_participante = filtros.get("cpf_participante")
        if cpf_participante:
            consulta = self._filtrar_cpf_participante(
                consulta, str(cpf_participante)
            )
        if filtros.get("nome_participante"):
            consulta = consulta.filter(
                nome_participante__icontains=str(
                    filtros["nome_participante"]
                ).strip()
            )
        return consulta

    @staticmethod
    def _filtrar_cpf_participante(
        consulta: QuerySet[Inscricao], cpf: str
    ) -> QuerySet[Inscricao]:
        digitos = cpf.strip().replace(".", "").replace("-", "")
        if (
            not (digitos.isascii() and digitos.isdecimal())
            or len(digitos) > 11
        ):
            return consulta.none()
        if len(digitos) == 11:
            return consulta.filter(
                cpf_participante__in=(digitos, formatar_cpf(digitos)),
            )
        return consulta.alias(
            cpf_participante_sem_pontuacao=Replace(
                Replace("cpf_participante", Value(".")), Value("-")
            )
        ).filter(cpf_participante_sem_pontuacao__startswith=digitos)

    def existe_inscricao_por_cpf_participante(self, cpf: str | None) -> bool:
        """Verifica inscrição do CPF do participante na edição vigente.

        Considera a edição ativa cuja data atual está entre o início das
        inscrições e o fim da edição.
        """
        digitos = "".join(c for c in (cpf or "") if c.isdigit())
        if len(digitos) != 11:
            raise ValidationError({"cpf": "Informe um CPF válido."})
        formatado = formatar_cpf(digitos)
        hoje = timezone.localdate()
        return Inscricao.objects.filter(
            cpf_participante__in=(digitos, formatado),
            edicao__status=StatusEdicao.ATIVA,
            edicao__inscricoes_inicio__lte=hoje,
            edicao__data_fim__gte=hoje,
        ).exists()

    def existe_inscricao_por_codigo_eol(
        self,
        codigo_eol: str | None,
        inscricao_uuid: str | None = None,
    ) -> bool:
        """Verifica o código EOL na edição vigente.

        Considera a edição ativa cuja data atual está entre o início das
        inscrições e o fim da edição. A inscrição em edição fica de fora.
        """
        valor = (codigo_eol or "").strip()
        if not valor:
            raise ValidationError(
                {"codigo_eol": "Informe um código EOL válido."}
            )
        hoje = timezone.localdate()
        consulta = Inscricao.objects.filter(
            codigo_eol=valor,
            edicao__status=StatusEdicao.ATIVA,
            edicao__inscricoes_inicio__lte=hoje,
            edicao__data_fim__gte=hoje,
        )
        if inscricao_uuid:
            consulta = consulta.exclude(uuid=inscricao_uuid)
        return consulta.exists()

    def obter(self, uuid: object) -> Inscricao:
        """Obtém uma inscrição pelo UUID público."""
        return Inscricao.objects.select_related("polo", "edicao").get(
            uuid=uuid
        )

    @transaction.atomic
    def criar(self, **dados: Any) -> Inscricao:
        """Cria inscrição vinculada à edição com inscrições abertas."""
        dados.pop("status", None)
        dados.pop("edicao", None)
        edicao = EdicaoService.obter_vigente_para_inscricoes()
        if edicao is None:
            raise ValidationError(
                {"edicao": "Não há edição com inscrições abertas."}
            )
        dados["edicao"] = edicao
        return Inscricao.objects.create(**dados)

    @transaction.atomic
    def atualizar(self, inscricao: Inscricao, **dados: Any) -> Inscricao:
        """Atualiza uma inscrição sem remover um cancelamento explícito."""
        dados.pop("uuid", None)
        dados.pop("status", None)
        dados.pop("ativo", None)
        dados.pop("edicao", None)
        inscricao.refresh_from_db()
        for campo, valor in dados.items():
            setattr(inscricao, campo, valor)
        inscricao.save()
        return inscricao

    @transaction.atomic
    def cancelar(self, inscricao: Inscricao) -> Inscricao:
        """Cancela manualmente a inscrição."""
        inscricao.refresh_from_db()
        inscricao.status = StatusInscricao.CANCELADA
        inscricao.save(update_fields=("status", "atualizado_em"))
        return inscricao

    @transaction.atomic
    def reativar(self, inscricao: Inscricao) -> Inscricao:
        """Reativa e recalcula o status com base nos dados atuais."""
        inscricao.refresh_from_db()
        inscricao.status = StatusInscricao.RASCUNHO
        inscricao.save()
        return inscricao

    def listar_polos_elegiveis(
        self, dre_codigo_eol: str | None = None
    ) -> QuerySet[Polo]:
        """Lista polos ativos oficiais da edição com inscrições abertas."""
        hoje = timezone.localdate()
        consulta = Polo.objects.filter(
            status=StatusPolo.ATIVO,
            definicoes__tipo=TipoPolo.OFICIAL,
            definicoes__edicao__inscricoes_inicio__lte=hoje,
            definicoes__edicao__inscricoes_fim__gte=hoje,
        ).distinct()
        if dre_codigo_eol and dre_codigo_eol.strip():
            consulta = consulta.filter(dre_codigo_eol=dre_codigo_eol.strip())
        return consulta.order_by("nome_polo")

    def listar_polos_oficiais(self) -> QuerySet[Polo]:
        """Lista polos que foram oficiais ao menos uma vez.

        A consulta do gestor não restringe por período de inscrição, DRE
        nem status do polo.
        """
        return (
            Polo.objects.filter(definicoes__tipo=TipoPolo.OFICIAL)
            .distinct()
            .order_by("nome_polo")
        )
