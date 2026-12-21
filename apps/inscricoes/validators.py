"""Regras de negócio compartilhadas do domínio de inscrições."""

from __future__ import annotations

from calendar import monthrange
from datetime import date

from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.utils.cpf import cpfs_sao_iguais
from apps.definicoes_polos.constants import TipoPolo
from apps.definicoes_polos.models import DefinicaoPolo
from apps.inscricoes.constants import GrupoInscricao, TipoEstudante
from apps.polos.constants import StatusPolo

MENSAGEM_DUPLICIDADE = (
    "Já existe inscrição com o identificador informado neste polo."
)
MENSAGEM_GRUPO_REDE = "Berçário e Mini Grupo exigem estudante da rede."
MENSAGEM_POLO_INVALIDO = (
    "O polo deve estar ativo e ter sido oficial ao menos uma vez."
)
MENSAGEM_DRE_POLO = "O polo selecionado não pertence à DRE informada."
MENSAGEM_CODIGO_EOL_OBRIGATORIO = "Informe o código EOL."
MENSAGEM_EOL_NAO_ENCONTRADO = (
    "Código EOL não encontrado. Verifique o número digitado e tente novamente."
)
MENSAGEM_INSCRICAO_EOL_EXISTENTE = (
    "Já existe uma inscrição para este participante na edição vigente."
)
MENSAGEM_CPF_OBRIGATORIO = "Informe o CPF do responsável."
MENSAGEM_CPFS_IGUAIS = (
    "O CPF do responsável não pode ser igual ao CPF do estudante. "
    "Verifique os dados informados."
)
MENSAGEM_CPF_NAO_ENCONTRADO = (
    "CPF não encontrado. Verifique o número digitado e tente novamente."
)
MENSAGEM_NOME_RESPONSAVEL_INSCRICAO = (
    "Informe o nome do(a) responsável pela inscrição."
)
MENSAGEM_CPF_RESPONSAVEL_INSCRICAO = (
    "Informe o CPF do(a) responsável pela inscrição."
)
MENSAGEM_ACEITE_LGPD_OBRIGATORIO = (
    "É obrigatório aceitar o termo de consentimento LGPD."
)

CAMPOS_COMPLETUDE = (
    "tipo_estudante",
    "grupo",
    "nome_participante",
    "data_nascimento",
    "responsavel_nome",
    "cep",
    "tipo_logradouro",
    "logradouro",
    "numero",
    "bairro",
    "cidade",
    "telefone_contato_1",
    "email",
    "dre_codigo_eol",
    "dre_nome",
    "edicao_id",
    "polo_id",
    "possui_deficiencia",
    "possui_problema_saude",
    "usuario_medicacao_ou_tratamento_continuo",
    "possui_restricao_medicamento_pronto_atendimento",
    "possui_convenio_medico",
)

CAMPOS_GRUPO_REDE = (
    "unidade_educacional",
    "unidade_educacional_codigo_eol",
    "unidade_educacional_tipo",
    "pode_ir_embora_sozinho",
    "autoriza_uso_piscina",
)

CAMPOS_GRUPO_EXTERNO = (
    "tipo_escola",
    "unidade_educacional",
    "nome_turma",
    "ano",
    "pode_ir_embora_sozinho",
    "autoriza_uso_piscina",
)


def _preenchido(valor: object) -> bool:
    """Trata strings vazias e valores nulos como não preenchidos."""
    return valor is not None and (
        not isinstance(valor, str) or bool(valor.strip())
    )


def inscricao_eh_completa(inscricao: object) -> bool:
    """Aplica a régua da fase e os campos de grupo de cada origem."""
    if any(
        not _preenchido(getattr(inscricao, campo, None))
        for campo in CAMPOS_COMPLETUDE
    ):
        return False
    tipo = getattr(inscricao, "tipo_estudante", "")
    if tipo == TipoEstudante.ESTUDANTE_DA_REDE:
        campo_identificador = "codigo_eol"
        campos_grupo = CAMPOS_GRUPO_REDE
    elif tipo == TipoEstudante.ESTUDANTE_EXTERNO:
        campo_identificador = "cpf_participante"
        campos_grupo = CAMPOS_GRUPO_EXTERNO
    else:
        return False
    participante_migrante_sem_cpf = getattr(
        inscricao, "participante_migrante_sem_cpf", False
    )
    if not (
        tipo == TipoEstudante.ESTUDANTE_EXTERNO
        and participante_migrante_sem_cpf
    ) and not _preenchido(getattr(inscricao, campo_identificador, None)):
        return False
    if getattr(inscricao, "pode_ir_embora_sozinho", None) is not True and (
        not _preenchido(getattr(inscricao, "responsavel_retirada", None))
    ):
        return False
    return all(
        _preenchido(getattr(inscricao, campo, None)) for campo in campos_grupo
    )


def calcular_idade_cheia(data_nascimento: date | None) -> int | None:
    """Devolve a idade em anos completos na data local de hoje.

    Sem data de nascimento, devolve ``None``. Em 29 de fevereiro, num
    ano que não é bissexto, o aniversário vale 1º de março.
    """
    if data_nascimento is None:
        return None
    hoje = timezone.localdate()
    idade = hoje.year - data_nascimento.year
    if hoje < _aniversario(data_nascimento, hoje.year):
        idade -= 1
    return idade


def calcular_idade_em_anos_meses_dias(
    data_nascimento: date | None,
) -> tuple[int, int, int] | None:
    """Devolve anos, meses e dias completos até a data atual."""
    if data_nascimento is None:
        return None

    hoje = timezone.localdate()
    if data_nascimento > hoje:
        return None

    anos = hoje.year - data_nascimento.year
    if hoje < _aniversario(data_nascimento, hoje.year):
        anos -= 1

    aniversario = _aniversario(data_nascimento, data_nascimento.year + anos)
    meses = 0
    for quantidade_meses in range(1, 12):
        ano, mes_indice = divmod(
            aniversario.year * 12 + aniversario.month - 1 + quantidade_meses,
            12,
        )
        mes = mes_indice + 1
        dia = min(aniversario.day, monthrange(ano, mes)[1])
        if date(ano, mes, dia) > hoje:
            break
        meses = quantidade_meses

    ano, mes_indice = divmod(
        aniversario.year * 12 + aniversario.month - 1 + meses,
        12,
    )
    mes = mes_indice + 1
    dia = min(aniversario.day, monthrange(ano, mes)[1])
    inicio_mes = date(ano, mes, dia)

    return anos, meses, (hoje - inicio_mes).days


def _aniversario(nascimento: date, ano: int) -> date:
    """Monta o aniversário no ano pedido, tratando 29 de fevereiro."""
    try:
        return date(ano, nascimento.month, nascimento.day)
    except ValueError:
        return date(ano, 3, 1)


def validar_tipo_e_grupo(inscricao: object) -> None:
    """Impede grupos de educação infantil para estudantes externos."""
    grupo = getattr(inscricao, "grupo", "")
    tipo = getattr(inscricao, "tipo_estudante", "")
    grupos_rede = {
        GrupoInscricao.BERCARIO_I,
        GrupoInscricao.BERCARIO_II,
        GrupoInscricao.MINI_GRUPO_I,
        GrupoInscricao.MINI_GRUPO_II,
    }
    if (
        grupo in grupos_rede
        and tipo
        and tipo != TipoEstudante.ESTUDANTE_DA_REDE
    ):
        raise ValidationError({"tipo_estudante": MENSAGEM_GRUPO_REDE})


def validar_polo_e_dre(inscricao: object) -> None:
    """Valida elegibilidade atual do polo e a coerência com a DRE."""
    polo = getattr(inscricao, "polo", None)
    if polo is None:
        return
    if (
        polo.status != StatusPolo.ATIVO
        or not DefinicaoPolo.objects.filter(
            polo_id=polo.pk, tipo=TipoPolo.OFICIAL
        ).exists()
    ):
        raise ValidationError({"polo": MENSAGEM_POLO_INVALIDO})
    dre = getattr(inscricao, "dre_codigo_eol", "")
    if dre and dre.strip() != polo.dre_codigo_eol.strip():
        raise ValidationError({"dre_codigo_eol": MENSAGEM_DRE_POLO})


def validar_unicidade(inscricao: object) -> None:
    """Evita duplicidade por CPF e Código EOL dentro do mesmo polo."""
    polo_id = getattr(inscricao, "polo_id", None)
    if not polo_id:
        return
    consulta = type(inscricao).objects.filter(polo_id=polo_id)
    if getattr(inscricao, "pk", None):
        consulta = consulta.exclude(pk=inscricao.pk)
    erros: dict[str, str] = {}
    for campo in ("cpf", "codigo_eol"):
        valor = (getattr(inscricao, campo, "") or "").strip()
        if valor and consulta.filter(**{campo: valor}).exists():
            erros[campo] = MENSAGEM_DUPLICIDADE
    if erros:
        raise ValidationError(erros)


def validar_cpfs_distintos(inscricao: object) -> None:
    """Impede a conclusão de inscrição externa com CPFs iguais."""
    if getattr(inscricao, "tipo_estudante", None) != (
        TipoEstudante.ESTUDANTE_EXTERNO
    ):
        return

    cpf = getattr(inscricao, "cpf", None)
    cpf_participante = getattr(inscricao, "cpf_participante", None)
    if cpfs_sao_iguais(cpf, cpf_participante) and inscricao_eh_completa(
        inscricao
    ):
        raise ValidationError({"cpf": MENSAGEM_CPFS_IGUAIS})

def validar_participante_migrante_sem_cpf(inscricao: object) -> None:
    """Padroniza os campos migratórios e limpa o RNM quando não aplicável."""
    participante_migrante_sem_cpf = (
        getattr(inscricao, "participante_migrante_sem_cpf", False) is True
    )
    registro_nacional_migratorio = (
        getattr(inscricao, "registro_nacional_migratorio", "") or ""
    )

    if getattr(inscricao, "tipo_estudante", None) != (
        TipoEstudante.ESTUDANTE_EXTERNO
    ):
        participante_migrante_sem_cpf = False
        registro_nacional_migratorio = ""

    if not participante_migrante_sem_cpf and registro_nacional_migratorio.strip():
        registro_nacional_migratorio = ""

    setattr(
        inscricao,
        "participante_migrante_sem_cpf",
        participante_migrante_sem_cpf,
    )
    setattr(
        inscricao,
        "registro_nacional_migratorio",
        registro_nacional_migratorio,
    )

def validar_informacoes_de_saude(inscricao: object) -> None:
    """Valida as informações de saúde do participante."""
    possui_deficiencia = getattr(inscricao, "possui_deficiencia", True)
    detalhes_deficiencia = getattr(inscricao, "deficiencias", [])
    outra_deficiencia = getattr(inscricao, "outra_deficiencia", "")

    possui_problema_saude = getattr(inscricao, "possui_problema_saude", True)
    detalhes_problema_saude = getattr(inscricao, "problemas_saude", [])
    outro_problema_saude = getattr(inscricao, "outro_problema_saude", "")

    usuario_medicacao = getattr(
        inscricao, "usuario_medicacao_ou_tratamento_continuo", True
    )
    detalhe_medicacao = getattr(
        inscricao, "medicacao_ou_tratamento_continuo", ""
    )

    possui_restricao = getattr(
        inscricao, "possui_restricao_medicamento_pronto_atendimento", True
    )
    detalhe_restricao = getattr(
        inscricao, "restricao_medicamento_pronto_atendimento", ""
    )

    possui_convenio = getattr(inscricao, "possui_convenio_medico", True)
    detalhe_convenio = getattr(inscricao, "convenio_medico", "")

    regras = (
        (
            possui_deficiencia and not detalhes_deficiencia,
            "deficiencias",
            "Informe a(s) deficiência(s).",
        ),
        (
            "OUTRA" in detalhes_deficiencia and not outra_deficiencia,
            "outra_deficiencia",
            "É obrigatório informar a outra deficiência.",
        ),
        (
            possui_problema_saude and not detalhes_problema_saude,
            "problemas_saude",
            "Informe o(s) problema(s) de saúde.",
        ),
        (
            "OUTRO" in detalhes_problema_saude and not outro_problema_saude,
            "outro_problema_saude",
            "É obrigatório informar o outro problema de saúde.",
        ),
        (
            usuario_medicacao and not detalhe_medicacao,
            "medicacao_ou_tratamento_continuo",
            "Detalhe da medicação ou tratamento contínuo é obrigatório.",
        ),
        (
            possui_restricao and not detalhe_restricao,
            "restricao_medicamento_pronto_atendimento",
            "Detalhe da restrição de medicamento em pronto atendimento "
            "é obrigatório.",
        ),
        (
            possui_convenio and not detalhe_convenio,
            "convenio_medico",
            "Detalhe do convênio médico é obrigatório.",
        ),
    )

    for invalida, campo, mensagem in regras:
        if invalida:
            raise ValidationError({campo: mensagem})

def validar_aceite_lgpd(inscricao: object) -> None:
    """Valida se o termo de LGPD foi aceito."""
    aceitou_termo_lgpd = getattr(inscricao, "aceitou_termo_lgpd", False)
    if not aceitou_termo_lgpd:
        raise ValidationError(
            {"aceitou_termo_lgpd": MENSAGEM_ACEITE_LGPD_OBRIGATORIO}
        )


def validar_responsavel_pela_inscricao(inscricao: object) -> None:
    """Exige nome e CPF quando o responsável legal não faz a inscrição."""
    realiza = getattr(inscricao, "responsavel_legal_realiza_inscricao", None)
    if realiza is not False:
        return

    erros: dict[str, str] = {}
    if not _preenchido(
        getattr(inscricao, "responsavel_pela_inscricao_nome", "")
    ):
        erros["responsavel_pela_inscricao_nome"] = (
            MENSAGEM_NOME_RESPONSAVEL_INSCRICAO
        )
    if not _preenchido(
        getattr(inscricao, "responsavel_pela_inscricao_cpf", "")
    ):
        erros["responsavel_pela_inscricao_cpf"] = (
            MENSAGEM_CPF_RESPONSAVEL_INSCRICAO
        )
    if erros:
        raise ValidationError(erros)


def validar_inscricao(inscricao: object) -> None:
    """Executa todas as validações de domínio da inscrição."""
    erros: dict[str, list[str]] = {}
    for validador in (
        validar_tipo_e_grupo,
        validar_polo_e_dre,
        validar_unicidade,
        validar_cpfs_distintos,
        validar_participante_migrante_sem_cpf,
        validar_informacoes_de_saude,
        validar_responsavel_pela_inscricao,
        validar_aceite_lgpd,
    ):
        try:
            validador(inscricao)
        except ValidationError as exc:
            mensagens = getattr(exc, "message_dict", {"__all__": exc.messages})
            for campo, valores in mensagens.items():
                erros.setdefault(campo, []).extend(
                    str(valor) for valor in valores
                )
    if erros:
        raise ValidationError(erros)
