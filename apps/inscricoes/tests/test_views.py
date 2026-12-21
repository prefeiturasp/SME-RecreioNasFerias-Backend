"""Testes dos endpoints HTTP de inscrições."""

from collections.abc import Callable
from datetime import date
from types import SimpleNamespace

import pytest
from django.core.exceptions import ValidationError
from freezegun import freeze_time
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APIClient

from apps.inscricoes.api.serializers import (
    InscricaoCadastroSerializer,
    InscricaoDetalheSerializer,
    InscricaoListagemSerializer,
)
from apps.inscricoes.api.views.inscricao_viewset import InscricaoViewSet
from apps.inscricoes.constants import (
    GrupoInscricao,
    SituacaoInscricaoEstudante,
    StatusInscricao,
    TipoEscola,
    TipoEstudante,
)
from apps.inscricoes.exceptions import InscricaoExistenteError
from apps.inscricoes.models import Inscricao
from apps.inscricoes.services.inscricao_service import (
    EstudanteCpfResponsavel,
    InscricaoService,
)
from apps.inscricoes.validators import (
    MENSAGEM_ACEITE_LGPD_OBRIGATORIO,
    MENSAGEM_CPF_NAO_ENCONTRADO,
    MENSAGEM_CPF_RESPONSAVEL_INSCRICAO,
    MENSAGEM_EOL_NAO_ENCONTRADO,
    MENSAGEM_INSCRICAO_EOL_EXISTENTE,
    MENSAGEM_NOME_RESPONSAVEL_INSCRICAO,
)
from apps.integracoes.eol.exceptions import (
    EolConfigError,
    EolContratoError,
    EolIndisponivelError,
)
from apps.integracoes.eol.port import ParticipanteRedeEol

pytestmark = pytest.mark.django_db

URL = "/api/v1/inscricoes/"


def _payload(
    polo, *, tipo=TipoEstudante.ESTUDANTE_EXTERNO
) -> dict[str, object]:
    """Monta um payload completo de inscrição externa."""
    return {
        "polo": str(polo.uuid),
        "tipo_estudante": tipo,
        "grupo": GrupoInscricao.ONZE_A_14_ANOS,
        "cpf_participante": "12312312312",
        "nome_participante": "Participante da API",
        "data_nascimento": "2015-05-19",
        "responsavel_nome": "Responsável da API",
        "cep": "01001000",
        "tipo_logradouro": "Rua",
        "logradouro": "Principal",
        "numero": "10",
        "bairro": "Centro",
        "cidade": "São Paulo",
        "telefone_contato_1": "11911111111",
        "email": "responsavel@api.example",
        "dre_codigo_eol": polo.dre_codigo_eol,
        "dre_nome": polo.dre_nome,
        "tipo_escola": TipoEscola.ESTADUAL,
        "unidade_educacional": "Escola Externa",
        "nome_turma": "7A",
        "ano": "7",
        "pode_ir_embora_sozinho": False,
        "responsavel_retirada": "Responsável da API",
        "autoriza_uso_piscina": False,
        "aceitou_termo_lgpd": True,
    }


def test_rotas_exigem_autenticacao(api_client) -> None:
    """As rotas de inscrições exigem autenticação."""
    response = api_client.get(URL)

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_cria_e_recupera_inscricao_com_detalhes(
    cliente_autenticado,
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
) -> None:
    """POST cria e GET retorna os resumos de polo e edição."""
    polo = polo_factory()
    edicao = edicao_factory(
        inscricoes_inicio=date.today(), inscricoes_fim=date.today()
    )
    definicao_polo_factory(polo=polo, edicao=edicao, tipo="oficial")
    payload = _payload(polo)

    criado = cliente_autenticado.post(URL, payload, format="json")
    recuperado = cliente_autenticado.get(f"{URL}{criado.data['uuid']}/")

    assert criado.status_code == status.HTTP_201_CREATED
    assert criado.data["status"] == StatusInscricao.COMPLETA
    assert recuperado.status_code == status.HTTP_200_OK
    assert recuperado.data["polo"] == {
        "uuid": str(polo.uuid),
        "nome_polo": polo.nome_polo,
    }
    assert recuperado.data["edicao"] == {
        "uuid": str(edicao.uuid),
        "nome": edicao.nome,
    }


@pytest.mark.parametrize(
    "tipo",
    [TipoEstudante.ESTUDANTE_EXTERNO, TipoEstudante.ESTUDANTE_DA_REDE],
)
def test_envia_confirmacao_ao_criar_inscricao_completa(
    cliente_autenticado,
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
    django_capture_on_commit_callbacks,
    mailoutbox,
    tipo: TipoEstudante,
) -> None:
    polo = polo_factory()
    edicao = edicao_factory(
        inscricoes_inicio=date.today(), inscricoes_fim=date.today()
    )
    definicao_polo_factory(polo=polo, edicao=edicao, tipo="oficial")
    payload = _payload(polo, tipo=tipo)
    if tipo == TipoEstudante.ESTUDANTE_DA_REDE:
        payload.update(
            codigo_eol="6034178",
            unidade_educacional_codigo_eol="094633",
            unidade_educacional_tipo="EMEI",
        )

    with django_capture_on_commit_callbacks(execute=True):
        criado = cliente_autenticado.post(URL, payload, format="json")
        assert not mailoutbox

    assert criado.status_code == status.HTTP_201_CREATED
    assert criado.data["status"] == StatusInscricao.COMPLETA
    assert len(mailoutbox) == 1
    email = mailoutbox[0]
    assert email.subject == "Inscrição Recreio nas Férias"
    assert email.to == [payload["email"]]
    assert "Olá, Responsável da API!" in email.body
    assert "Participante da API" in email.body
    assert edicao.nome in email.body
    periodo = f"{edicao.data_inicio:%d/%m/%Y} a {edicao.data_fim:%d/%m/%Y}"
    assert periodo in email.body
    assert polo.nome_polo in email.body


def test_envia_confirmacao_apenas_na_primeira_conclusao_do_rascunho(
    cliente_autenticado,
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
    django_capture_on_commit_callbacks,
    mailoutbox,
) -> None:
    polo = polo_factory()
    edicao = edicao_factory(
        inscricoes_inicio=date.today(), inscricoes_fim=date.today()
    )
    definicao_polo_factory(polo=polo, edicao=edicao, tipo="oficial")
    payload = _payload(polo)
    sem_telefone = {"telefone_contato_1": ""}
    telefone = {"telefone_contato_1": payload["telefone_contato_1"]}

    with django_capture_on_commit_callbacks(execute=True):
        criado = cliente_autenticado.post(
            URL, {**payload, **sem_telefone}, format="json"
        )

    assert criado.status_code == status.HTTP_201_CREATED
    assert criado.data["status"] == StatusInscricao.RASCUNHO
    assert not mailoutbox

    url = f"{URL}{criado.data['uuid']}/"
    with django_capture_on_commit_callbacks(execute=True):
        finalizada = cliente_autenticado.patch(url, telefone, format="json")

    assert finalizada.status_code == status.HTTP_200_OK
    assert finalizada.data["status"] == StatusInscricao.COMPLETA
    assert len(mailoutbox) == 1

    with django_capture_on_commit_callbacks(execute=True):
        editada = cliente_autenticado.patch(
            url, {"nome_participante": "Nome atualizado"}, format="json"
        )
        rascunho = cliente_autenticado.patch(url, sem_telefone, format="json")
        concluida = cliente_autenticado.patch(url, telefone, format="json")

    assert editada.data["status"] == StatusInscricao.COMPLETA
    assert rascunho.data["status"] == StatusInscricao.RASCUNHO
    assert concluida.data["status"] == StatusInscricao.COMPLETA
    assert len(mailoutbox) == 1


def test_api_rejeita_cadastro_sem_aceite_lgpd(
    cliente_autenticado,
    edicao_factory,
) -> None:
    """O aceite é obrigatório mesmo que os dados deixem a inscrição rascunho."""
    edicao_factory(
        inscricoes_inicio=date.today(),
        inscricoes_fim=date.today(),
    )
    resposta = cliente_autenticado.post(
        URL,
        {
            "tipo_estudante": TipoEstudante.ESTUDANTE_EXTERNO,
            "grupo": GrupoInscricao.ONZE_A_14_ANOS,
        },
        format="json",
    )

    assert resposta.status_code == status.HTTP_400_BAD_REQUEST
    assert resposta.data == {
        "detalhe": MENSAGEM_ACEITE_LGPD_OBRIGATORIO,
    }


def test_lista_aplica_filtros_e_retorna_polo_nome(
    cliente_autenticado,
    inscricao_completa_factory,
) -> None:
    """GET lista usa os filtros funcionais da tela."""
    inscricao = inscricao_completa_factory(nome_participante="Filtrável")
    inscricao_completa_factory(nome_participante="Não retornar")

    response = cliente_autenticado.get(
        URL,
        {
            "tipo_estudante": inscricao.tipo_estudante,
            "polo": str(inscricao.polo.uuid),
            "codigo_eol": inscricao.codigo_eol,
            "cpf": inscricao.cpf,
            "nome_participante": "filtrável",
            "grupo": inscricao.grupo,
            "status": inscricao.status,
            "desabilita_paginacao": "true",
        },
    )

    assert response.status_code == status.HTTP_200_OK
    assert len(response.data) == 1
    assert response.data[0]["polo_nome"] == inscricao.polo.nome_polo
    assert "pode_ir_embora_sozinho" not in response.data[0]
    assert "aluno_rede_municipal" not in response.data[0]
    assert "unidade_educacional" not in response.data[0]
    assert "unidade_educacional_codigo_eol" not in response.data[0]
    assert "unidade_educacional_tipo" not in response.data[0]
    assert "responsavel_legal_realiza_inscricao" not in response.data[0]
    assert "responsavel_pela_inscricao_nome" not in response.data[0]
    assert "responsavel_pela_inscricao_cpf" not in response.data[0]


@pytest.mark.parametrize(
    ("cpf_consultado", "com_mascara"),
    [("24681357900", False), ("246.813.579-00", True), ("6813", False)],
)
def test_lista_filtra_pelo_cpf_do_responsavel_no_formato_armazenado(
    cliente_autenticado: APIClient,
    inscricao_factory: Callable[..., Inscricao],
    cpf_consultado: str,
    com_mascara: bool,
) -> None:
    sem_pontuacao = inscricao_factory(cpf="24681357900")
    com_pontuacao = inscricao_factory(cpf="246.813.579-00")
    inscricao_factory(cpf_participante="24681357900")

    resposta = cliente_autenticado.get(URL, {"cpf": cpf_consultado})

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.data["count"] == 1
    esperado = com_pontuacao if com_mascara else sem_pontuacao
    assert resposta.data["results"][0]["uuid"] == str(esperado.uuid)


@pytest.mark.parametrize(
    "filtros",
    [
        {"cpf": "24681357900"},
        {"cpf_participante": "97531864200"},
        {"cpf_participante": "975"},
        {"cpf": "24681357900", "cpf_participante": "97531864200"},
    ],
)
def test_lista_mantem_filtros_de_cpf_ao_mudar_de_pagina(
    cliente_autenticado: APIClient,
    inscricao_factory: Callable[..., Inscricao],
    filtros: dict[str, str],
) -> None:
    primeira_inscricao = inscricao_factory(
        cpf="24681357900", cpf_participante="97531864200"
    )
    segunda_inscricao = inscricao_factory(
        cpf="24681357900", cpf_participante="97531864200"
    )
    inscricao_factory()
    parametros = {**filtros, "page_size": "1"}

    primeira = cliente_autenticado.get(URL, parametros)
    segunda = cliente_autenticado.get(URL, {**parametros, "page": "2"})

    for pagina in (primeira, segunda):
        assert pagina.status_code == status.HTTP_200_OK
        assert pagina.data["count"] == 2
        assert len(pagina.data["results"]) == 1
    assert {
        primeira.data["results"][0]["uuid"],
        segunda.data["results"][0]["uuid"],
    } == {str(primeira_inscricao.uuid), str(segunda_inscricao.uuid)}


@pytest.mark.parametrize("cpf_consultado", ["12345678912", "123.456.789-12"])
def test_lista_filtra_cpf_participante_com_ou_sem_pontuacao(
    cliente_autenticado: APIClient,
    inscricao_factory: Callable[..., Inscricao],
    cpf_consultado: str,
) -> None:
    rascunho = inscricao_factory(
        cpf="24681357900", cpf_participante=cpf_consultado
    )
    cancelada = inscricao_factory(
        cpf="975.318.642-00",
        cpf_participante=cpf_consultado,
        status=StatusInscricao.CANCELADA,
    )
    inscricao_factory(cpf="12345678912", cpf_participante="12345678999")

    resposta = cliente_autenticado.get(
        URL, {"cpf_participante": cpf_consultado}
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.data["count"] == 2
    resultados = resposta.data["results"]
    assert {item["uuid"]: item["cpf"] for item in resultados} == {
        str(rascunho.uuid): rascunho.cpf,
        str(cancelada.uuid): cancelada.cpf,
    }
    for item in resultados:
        assert item["cpf_participante_anonimizado"] == "123.XXX.XXX-12"
        assert "cpf_participante" not in item

    resposta = cliente_autenticado.get(
        URL, {"cpf": cancelada.cpf, "cpf_participante": cpf_consultado}
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.data["count"] == 1
    assert resposta.data["results"][0]["uuid"] == str(cancelada.uuid)

    detalhe = cliente_autenticado.get(f"{URL}{cancelada.uuid}/")

    assert detalhe.status_code == status.HTTP_200_OK
    assert detalhe.data["cpf"] == cancelada.cpf
    assert detalhe.data["cpf_participante"] == cpf_consultado


@pytest.mark.parametrize("cpf_consultado", ["1", "154", "308"])
def test_lista_filtra_por_trecho_do_cpf_participante(
    cliente_autenticado: APIClient,
    inscricao_factory: Callable[..., Inscricao],
    cpf_consultado: str,
) -> None:
    com_pontuacao = inscricao_factory(cpf_participante="154.308.972-58")
    sem_pontuacao = inscricao_factory(cpf_participante="15430897259")
    inscricao_factory(cpf="15430897258", cpf_participante="72550762925")

    resposta = cliente_autenticado.get(
        URL, {"cpf_participante": cpf_consultado}
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.data["count"] == 2
    assert {item["uuid"] for item in resposta.data["results"]} == {
        str(com_pontuacao.uuid),
        str(sem_pontuacao.uuid),
    }


def test_lista_nao_ignora_pontuacao_do_cpf_participante_armazenado(
    cliente_autenticado: APIClient,
    inscricao_factory: Callable[..., Inscricao],
) -> None:
    inscricao_factory(cpf_participante="154.308.972-58")

    resposta = cliente_autenticado.get(
        URL, {"cpf_participante": "15430897258"}
    )

    assert resposta.status_code == status.HTTP_200_OK
    assert resposta.data["count"] == 0


def test_cria_e_recupera_informacoes_de_grupo(
    cliente_autenticado,
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
) -> None:
    """POST grava o grupo e GET devolve os mesmos campos."""
    polo = polo_factory()
    edicao = edicao_factory(
        inscricoes_inicio=date.today(),
        inscricoes_fim=date.today(),
    )
    definicao_polo_factory(polo=polo, edicao=edicao, tipo="oficial")
    payload = _payload(polo)
    payload.update(
        {
            "unidade_educacional": "EMEI Teste - 094633",
            "unidade_educacional_codigo_eol": "094633",
            "unidade_educacional_tipo": "EMEI",
            "nome_turma": "7C",
            "ano": "7",
            "pode_ir_embora_sozinho": False,
            "responsavel_retirada": "Maria",
            "autoriza_uso_piscina": True,
            "idade": 1,
            "aluno_rede_municipal": True,
        }
    )

    criado = cliente_autenticado.post(URL, payload, format="json")
    recuperado = cliente_autenticado.get(f"{URL}{criado.data['uuid']}/")

    assert criado.status_code == status.HTTP_201_CREATED
    assert criado.data["aluno_rede_municipal"] is False
    assert criado.data["pode_ir_embora_sozinho"] is False
    assert criado.data["autoriza_uso_piscina"] is True
    assert recuperado.status_code == status.HTTP_200_OK
    assert recuperado.data["unidade_educacional"] == "EMEI Teste - 094633"
    assert recuperado.data["unidade_educacional_codigo_eol"] == "094633"
    assert recuperado.data["unidade_educacional_tipo"] == "EMEI"
    assert recuperado.data["nome_turma"] == "7C"
    assert recuperado.data["ano"] == "7"
    assert recuperado.data["responsavel_retirada"] == "Maria"
    inscricao = Inscricao.objects.get(uuid=criado.data["uuid"])
    assert inscricao.pode_ir_embora_sozinho is False
    assert inscricao.responsavel_retirada == "Maria"


def test_grava_detalha_e_omite_responsavel_pela_inscricao_na_listagem(
    cliente_autenticado,
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
) -> None:
    """POST e PATCH gravam; o detalhe devolve e a lista não devolve."""
    polo = polo_factory()
    edicao = edicao_factory(
        inscricoes_inicio=date.today(),
        inscricoes_fim=date.today(),
    )
    definicao_polo_factory(polo=polo, edicao=edicao, tipo="oficial")
    payload = _payload(polo)
    payload.update(
        {
            "responsavel_legal_realiza_inscricao": False,
            "responsavel_pela_inscricao_nome": "Tia Ana",
            "responsavel_pela_inscricao_cpf": "12345678909",
        }
    )

    criado = cliente_autenticado.post(URL, payload, format="json")
    recuperado = cliente_autenticado.get(f"{URL}{criado.data['uuid']}/")
    listagem = cliente_autenticado.get(URL, {"desabilita_paginacao": "true"})
    atualizado = cliente_autenticado.patch(
        f"{URL}{criado.data['uuid']}/",
        {
            "responsavel_legal_realiza_inscricao": True,
            "responsavel_pela_inscricao_nome": "",
            "responsavel_pela_inscricao_cpf": "",
        },
        format="json",
    )

    assert criado.status_code == status.HTTP_201_CREATED
    assert criado.data["responsavel_legal_realiza_inscricao"] is False
    assert criado.data["status"] == StatusInscricao.COMPLETA
    assert recuperado.status_code == status.HTTP_200_OK
    assert recuperado.data["responsavel_pela_inscricao_nome"] == "Tia Ana"
    assert recuperado.data["responsavel_pela_inscricao_cpf"] == "12345678909"
    assert "responsavel_legal_realiza_inscricao" not in listagem.data[0]
    assert "responsavel_pela_inscricao_nome" not in listagem.data[0]
    assert "responsavel_pela_inscricao_cpf" not in listagem.data[0]
    assert atualizado.status_code == status.HTTP_200_OK
    assert atualizado.data["responsavel_legal_realiza_inscricao"] is True
    assert atualizado.data["responsavel_pela_inscricao_nome"] == ""
    assert atualizado.data["responsavel_pela_inscricao_cpf"] == ""
    inscricao = Inscricao.objects.get(uuid=criado.data["uuid"])
    assert inscricao.responsavel_legal_realiza_inscricao is True
    assert inscricao.responsavel_pela_inscricao_nome == ""
    assert inscricao.responsavel_pela_inscricao_cpf == ""


def test_resposta_sim_nao_exige_identificacao_extra(
    cliente_autenticado,
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
) -> None:
    """Sim grava a inscrição completa sem nome e CPF extras."""
    polo = polo_factory()
    edicao = edicao_factory(
        inscricoes_inicio=date.today(),
        inscricoes_fim=date.today(),
    )
    definicao_polo_factory(polo=polo, edicao=edicao, tipo="oficial")
    payload = _payload(polo)
    payload["responsavel_legal_realiza_inscricao"] = True

    criado = cliente_autenticado.post(URL, payload, format="json")

    assert criado.status_code == status.HTTP_201_CREATED
    assert criado.data["status"] == StatusInscricao.COMPLETA
    assert criado.data["responsavel_legal_realiza_inscricao"] is True
    assert criado.data["responsavel_pela_inscricao_nome"] == ""
    assert criado.data["responsavel_pela_inscricao_cpf"] == ""


@pytest.mark.parametrize(
    ("nome", "cpf", "mensagem"),
    [
        ("", "12345678909", MENSAGEM_NOME_RESPONSAVEL_INSCRICAO),
        ("Tia Ana", "   ", MENSAGEM_CPF_RESPONSAVEL_INSCRICAO),
    ],
)
def test_recusa_terceiro_sem_nome_ou_cpf(
    cliente_autenticado,
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
    nome: str,
    cpf: str,
    mensagem: str,
) -> None:
    """Não sem nome ou sem CPF responde 400 e não grava."""
    polo = polo_factory()
    edicao = edicao_factory(
        inscricoes_inicio=date.today(),
        inscricoes_fim=date.today(),
    )
    definicao_polo_factory(polo=polo, edicao=edicao, tipo="oficial")
    payload = _payload(polo)
    payload.update(
        {
            "responsavel_legal_realiza_inscricao": False,
            "responsavel_pela_inscricao_nome": nome,
            "responsavel_pela_inscricao_cpf": cpf,
        }
    )

    criado = cliente_autenticado.post(URL, payload, format="json")

    assert criado.status_code == status.HTTP_400_BAD_REQUEST
    assert criado.data == {"detalhe": mensagem}
    assert Inscricao.objects.count() == 0


def test_rede_sem_informacoes_de_grupo_permanece_rascunho(
    cliente_autenticado,
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
) -> None:
    """A rede só fica completa com unidade, saída, retirada e piscina."""
    polo = polo_factory()
    edicao = edicao_factory(
        inscricoes_inicio=date.today(),
        inscricoes_fim=date.today(),
    )
    definicao_polo_factory(polo=polo, edicao=edicao, tipo="oficial")
    payload = _payload(polo, tipo=TipoEstudante.ESTUDANTE_DA_REDE)
    payload["codigo_eol"] = "6034178"

    criado = cliente_autenticado.post(URL, payload, format="json")
    atualizado = cliente_autenticado.patch(
        f"{URL}{criado.data['uuid']}/",
        {
            "pode_ir_embora_sozinho": False,
            "autoriza_uso_piscina": False,
            "responsavel_retirada": "Maria",
            "unidade_educacional": "EMEI Teste - 094633",
            "unidade_educacional_codigo_eol": "094633",
            "unidade_educacional_tipo": "EMEI",
        },
        format="json",
    )

    assert criado.status_code == status.HTTP_201_CREATED
    assert criado.data["status"] == StatusInscricao.RASCUNHO
    assert atualizado.status_code == status.HTTP_200_OK
    assert atualizado.data["status"] == StatusInscricao.COMPLETA


@pytest.mark.parametrize(
    "tipo",
    [TipoEstudante.ESTUDANTE_EXTERNO, TipoEstudante.ESTUDANTE_DA_REDE],
)
def test_valida_cpfs_iguais_apenas_para_estudante_externo(
    cliente_autenticado,
    polo_factory,
    definicao_polo_factory,
    edicao_factory,
    tipo: TipoEstudante,
) -> None:
    polo = polo_factory()
    edicao = edicao_factory(
        inscricoes_inicio=date.today(), inscricoes_fim=date.today()
    )
    definicao_polo_factory(polo=polo, edicao=edicao, tipo="oficial")
    payload = _payload(polo, tipo=tipo)
    if tipo == TipoEstudante.ESTUDANTE_DA_REDE:
        payload.update(
            codigo_eol="6034178",
            unidade_educacional_codigo_eol="094633",
            unidade_educacional_tipo="EMEI",
        )
    cpf_igual = "123.123.123-12"
    mensagem = (
        "O CPF do responsável não pode ser igual ao CPF do estudante. "
        "Verifique os dados informados."
    )

    if tipo == TipoEstudante.ESTUDANTE_EXTERNO:
        recusada = cliente_autenticado.post(
            URL, {**payload, "cpf": cpf_igual}, format="json"
        )
        assert recusada.status_code == status.HTTP_400_BAD_REQUEST
        assert recusada.data["detalhe"] == mensagem

    cpf_distinto = "52998224725"
    criada = cliente_autenticado.post(
        URL, {**payload, "cpf": cpf_distinto}, format="json"
    )
    assert criada.status_code == status.HTTP_201_CREATED
    assert criada.data["status"] == StatusInscricao.COMPLETA

    url = f"{URL}{criada.data['uuid']}/"
    atualizada = cliente_autenticado.patch(
        url, {"cpf": cpf_igual}, format="json"
    )
    cpf_salvo = Inscricao.objects.get(uuid=criada.data["uuid"]).cpf
    if tipo == TipoEstudante.ESTUDANTE_EXTERNO:
        assert atualizada.status_code == status.HTTP_400_BAD_REQUEST
        assert atualizada.data["detalhe"] == mensagem
        assert cpf_salvo == cpf_distinto
    else:
        assert atualizada.status_code == status.HTTP_200_OK
        assert cpf_salvo == cpf_igual


def test_cria_rascunho_atualiza_e_remove(
    cliente_autenticado,
    polo_factory,
    edicao_factory,
) -> None:
    """A API permite criar rascunho, atualizar e remover."""
    edicao = edicao_factory(
        inscricoes_inicio=date.today(), inscricoes_fim=date.today()
    )
    criado = cliente_autenticado.post(
        URL,
        {
            "tipo_estudante": TipoEstudante.ESTUDANTE_EXTERNO,
            "grupo": GrupoInscricao.ONZE_A_14_ANOS,
            "edicao": str(edicao.uuid),
            "aceitou_termo_lgpd": True,
        },
        format="json",
    )
    atualizado = cliente_autenticado.patch(
        f"{URL}{criado.data['uuid']}/",
        {"nome_participante": "Rascunho atualizado"},
        format="json",
    )
    removido = cliente_autenticado.delete(f"{URL}{criado.data['uuid']}/")

    assert criado.status_code == status.HTTP_201_CREATED
    assert atualizado.status_code == status.HTTP_200_OK
    assert removido.status_code == status.HTTP_204_NO_CONTENT


def test_cancela_e_reativa_inscricao(
    cliente_autenticado,
    inscricao_completa_factory,
) -> None:
    """As ações manuais alteram o ciclo de vida da inscrição."""
    inscricao = inscricao_completa_factory()

    cancelada = cliente_autenticado.post(
        f"{URL}{inscricao.uuid}/cancelar/", {}, format="json"
    )
    reativada = cliente_autenticado.post(
        f"{URL}{inscricao.uuid}/reativar/", {}, format="json"
    )

    assert cancelada.status_code == status.HTTP_200_OK
    assert cancelada.data["status"] == StatusInscricao.CANCELADA
    assert reativada.status_code == status.HTTP_200_OK
    assert reativada.data["status"] == StatusInscricao.COMPLETA


def test_historico_da_inscricao_retorna_resposta_paginada(
    cliente_autenticado: APIClient,
    inscricao_factory: Callable[..., Inscricao],
) -> None:
    """GET histórico usa o serviço, serializa os registros e pagina a resposta."""
    inscricao = inscricao_factory(nome_participante="Participante do histórico")

    response = cliente_autenticado.get(
        f"{URL}{inscricao.uuid}/historico/",
        {"page_size": 1},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["count"] == 1
    assert len(response.data["results"]) == 1
    registro = response.data["results"][0]
    assert registro["tipo_operacao"] == "INCLUSAO"
    assert registro["inscricao_uuid"] == str(inscricao.uuid)
    assert registro["participante_nome"] == "Participante do histórico"
    assert "alteracoes" in registro


def test_lista_polos_elegiveis_com_e_sem_paginacao(
    cliente_autenticado,
    inscricao_completa_factory,
) -> None:
    """A ação retorna polos oficiais com os dois formatos de paginação."""
    polo = inscricao_completa_factory().polo

    with freeze_time("2099-01-01 12:00:00"):
        paginado = cliente_autenticado.get(
            f"{URL}polos-elegiveis/",
            {"dre_codigo_eol": polo.dre_codigo_eol},
        )
        sem_paginacao = cliente_autenticado.get(
            f"{URL}polos-elegiveis/",
            {
                "dre_codigo_eol": polo.dre_codigo_eol,
                "desabilita_paginacao": "true",
            },
        )

    assert paginado.status_code == status.HTTP_200_OK
    assert "results" in paginado.data
    assert sem_paginacao.status_code == status.HTTP_200_OK
    assert sem_paginacao.data[0]["nome_polo"] == polo.nome_polo


def test_lista_polos_oficiais_com_e_sem_paginacao(
    cliente_autenticado,
    inscricao_completa_factory,
) -> None:
    """A consulta devolve o polo oficial fora do período de inscrição."""
    polo = inscricao_completa_factory().polo

    with freeze_time("2099-06-10 12:00:00"):
        paginado = cliente_autenticado.get(f"{URL}polos-oficiais/")
        sem_paginacao = cliente_autenticado.get(
            f"{URL}polos-oficiais/",
            {"desabilita_paginacao": "true"},
        )

    assert paginado.status_code == status.HTTP_200_OK
    assert paginado.data["results"][0]["uuid"] == str(polo.uuid)
    assert paginado.data["results"][0]["nome_polo"] == polo.nome_polo
    assert sem_paginacao.status_code == status.HTTP_200_OK
    assert sem_paginacao.data[0]["nome_polo"] == polo.nome_polo


def test_uuid_inexistente_retorna_400(cliente_autenticado) -> None:
    """UUID inexistente é convertido em erro de validação."""
    response = cliente_autenticado.get(
        f"{URL}baa03608-83dc-4c6d-9b5a-8dd36b429044/"
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_view_seleciona_serializers_por_acao() -> None:
    """O ViewSet seleciona o contrato correto para cada ação."""
    view = InscricaoViewSet()

    view.action = "list"
    assert view.get_serializer_class() is InscricaoListagemSerializer
    view.action = "retrieve"
    assert view.get_serializer_class() is InscricaoDetalheSerializer
    view.action = "create"
    assert view.get_serializer_class() is InscricaoCadastroSerializer


def test_service_lista_polos_elegiveis_sem_filtro() -> None:
    """A consulta de polos também funciona sem filtro de DRE."""
    resultado = InscricaoService().listar_polos_elegiveis()

    assert resultado.count() == 0


def test_view_polos_elegiveis_com_paginacao_desabilitada(
    inscricao_completa_factory,
) -> None:
    """A action suporta o ramo em que a paginação não retorna página."""
    polo = inscricao_completa_factory().polo
    view = InscricaoViewSet()
    request = SimpleNamespace(
        query_params={
            "dre_codigo_eol": polo.dre_codigo_eol,
            "desabilita_paginacao": "true",
        }
    )

    with freeze_time("2099-01-01 12:00:00"):
        response = view.polos_elegiveis(request)

    assert isinstance(response, Response)
    assert response.status_code == 200
    assert response.data[0]["nome_polo"] == polo.nome_polo


def test_view_polos_oficiais_com_paginacao_desabilitada(
    inscricao_completa_factory,
) -> None:
    """A action suporta o ramo em que a paginação não retorna página."""
    polo = inscricao_completa_factory().polo
    view = InscricaoViewSet()
    request = SimpleNamespace(query_params={"desabilita_paginacao": "true"})

    response = view.polos_oficiais(request)

    assert isinstance(response, Response)
    assert response.status_code == 200
    assert response.data[0]["nome_polo"] == polo.nome_polo


def test_view_retorna_valores_dos_choices(cliente_autenticado) -> None:
    """A action de catálogos retorna value e label dos choices."""
    response = cliente_autenticado.get("/api/v1/inscricoes/valores-choices/")

    assert response.status_code == 200
    assert response.data["grupo_inscricao"][0] == {
        "value": "BERCARIO_I",
        "label": "Berçário I",
    }


def _participante() -> ParticipanteRedeEol:
    """Monta um participante mínimo para o contrato HTTP."""
    return ParticipanteRedeEol(
        codigo_aluno=6034178,
        tipo_turno=0,
        ano_letivo=2026,
        nome_aluno="ANNA JULIA ARAUJO SA",
        nome_social_aluno="",
        codigo_situacao_matricula=3,
        situacao_matricula="Transferido",
        data_situacao="2026-05-15T17:25:21.483",
        data_nascimento="2013-10-16",
        numero_aluno_chamada="001",
        codigo_turma=3026798,
        nome_responsavel="SAMARA LIMA ARAUJO",
        tipo_responsavel="1",
        celular_responsavel="",
        data_atualizacao_contato="2024-02-09T11:18:16.11",
        codigo_tipo_turma=1,
        turma_nome="",
        etapa_ensino="",
        ciclo_ensino="",
        desc_etapa_ensino="",
        desc_ciclo_ensino="",
        data_atualizacao_tabela="2026-05-15T17:25:21.483",
        nome_mae="SAMARA LIMA ARAUJO",
        sexo="F",
        grupo_etnico="RECUSOU INFORMAR",
        nacionalidade="B",
        eh_imigrante=False,
        nis="23703487417",
        cns="",
        numero="72",
        complemento="",
        bairro="VILA SANTA CRUZ ZONA LESTE",
        cep="08411-010",
        cidade="SAO PAULO",
        uf="SP",
        tipo_logradouro="Rua",
        logradouro="DA PASSAGEM FUNDA",
        nome_turma="7C",
        ano="7",
        unidade_educacional="EMEF Professora Teste",
        unidade_educacional_codigo_eol="094633",
        unidade_educacional_tipo="EMEF",
    )


def test_participante_eol_exige_autenticacao(api_client) -> None:
    """A consulta de participante exige autenticação."""
    response = api_client.get(f"{URL}participante-eol/")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_participante_eol_devolve_nome(
    cliente_autenticado,
    monkeypatch,
) -> None:
    """O GET devolve só os campos que preenchem o formulário."""
    participante = _participante()

    def _consultar(
        _self: InscricaoService,
        codigo_eol: str | None,
        inscricao_uuid: str | None = None,
    ) -> ParticipanteRedeEol:
        assert codigo_eol == "6034178"
        return participante

    monkeypatch.setattr(
        InscricaoService,
        "consultar_participante_por_eol",
        _consultar,
    )

    with freeze_time("2026-10-16 12:00:00"):
        response = cliente_autenticado.get(
            f"{URL}participante-eol/",
            {"codigo_eol": "6034178"},
        )

    assert response.status_code == status.HTTP_200_OK
    assert set(response.data) == {
        "codigo_eol",
        "nome_participante",
        "data_nascimento",
        "idade",
        "responsavel_nome",
        "responsavel_nome_social",
        "cep",
        "tipo_logradouro",
        "logradouro",
        "numero",
        "complemento",
        "bairro",
        "cidade",
        "telefone_contato_1",
        "telefone_contato_2",
        "email",
        "nome_turma",
        "ano",
        "unidade_educacional",
        "unidade_educacional_codigo_eol",
        "unidade_educacional_tipo",
    }
    assert response.data["codigo_eol"] == "6034178"
    assert response.data["nome_participante"] == "ANNA JULIA ARAUJO SA"
    assert response.data["responsavel_nome"] == "SAMARA LIMA ARAUJO"
    assert response.data["data_nascimento"] == "2013-10-16"
    assert response.data["idade"] == 13
    assert response.data["cep"] == "08411-010"
    assert response.data["logradouro"] == "DA PASSAGEM FUNDA"
    assert response.data["numero"] == "72"
    assert response.data["bairro"] == "VILA SANTA CRUZ ZONA LESTE"
    assert response.data["cidade"] == "SAO PAULO"
    assert response.data["telefone_contato_1"] == ""
    assert response.data["email"] == ""
    assert response.data["telefone_contato_2"] == ""
    assert response.data["responsavel_nome_social"] == ""
    assert response.data["complemento"] == ""
    assert response.data["nome_turma"] == "7C"
    assert response.data["ano"] == "7"
    assert response.data["unidade_educacional"] == (
        "EMEF - EMEF Professora Teste"
    )
    assert response.data["unidade_educacional_codigo_eol"] == "094633"
    assert response.data["unidade_educacional_tipo"] == "EMEF"


def test_participante_eol_nao_encontrado_nao_grava(
    cliente_autenticado,
    monkeypatch,
) -> None:
    """Código ausente na SME responde 400 e não cria inscrição."""

    def _consultar(
        _self: InscricaoService,
        codigo_eol: str | None,
        inscricao_uuid: str | None = None,
    ) -> ParticipanteRedeEol:
        raise ValidationError({"codigo_eol": MENSAGEM_EOL_NAO_ENCONTRADO})

    monkeypatch.setattr(
        InscricaoService,
        "consultar_participante_por_eol",
        _consultar,
    )

    response = cliente_autenticado.get(
        f"{URL}participante-eol/",
        {"codigo_eol": "000"},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {"detalhe": MENSAGEM_EOL_NAO_ENCONTRADO}
    assert Inscricao.objects.count() == 0


def test_participante_eol_retorna_erro_quando_ja_inscrito(
    cliente_autenticado,
    monkeypatch,
) -> None:
    """Inscrição na edição vigente retorna mensagem de erro HTTP 400."""

    def _consultar(
        _self: InscricaoService,
        codigo_eol: str | None,
        inscricao_uuid: str | None = None,
    ) -> ParticipanteRedeEol:
        assert codigo_eol == "6034178"
        raise InscricaoExistenteError(MENSAGEM_INSCRICAO_EOL_EXISTENTE)

    monkeypatch.setattr(
        InscricaoService,
        "consultar_participante_por_eol",
        _consultar,
    )

    response = cliente_autenticado.get(
        f"{URL}participante-eol/",
        {"codigo_eol": "6034178"},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {"detalhe": MENSAGEM_INSCRICAO_EOL_EXISTENTE}


def test_participante_eol_repassa_inscricao_em_edicao(
    cliente_autenticado,
    monkeypatch,
) -> None:
    """A consulta da edição encaminha o uuid que fica fora da duplicidade."""
    participante = _participante()
    inscricao_uuid = "11111111-1111-1111-1111-111111111111"

    def _consultar(
        _self: InscricaoService,
        codigo_eol: str | None,
        inscricao: str | None = None,
    ) -> ParticipanteRedeEol:
        assert codigo_eol == "6034178"
        assert inscricao == inscricao_uuid
        return participante

    monkeypatch.setattr(
        InscricaoService,
        "consultar_participante_por_eol",
        _consultar,
    )

    response = cliente_autenticado.get(
        f"{URL}participante-eol/",
        {"codigo_eol": "6034178", "inscricao": inscricao_uuid},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data["codigo_eol"] == "6034178"


def test_participante_eol_retorna_erro_de_configuracao(
    cliente_autenticado,
    monkeypatch,
) -> None:
    """Falha de configuração da EOL retorna HTTP 500."""

    def _consultar(
        _self: InscricaoService,
        codigo_eol: str | None,
        inscricao_uuid: str | None = None,
    ) -> ParticipanteRedeEol:
        raise EolConfigError("config")

    monkeypatch.setattr(
        InscricaoService,
        "consultar_participante_por_eol",
        _consultar,
    )

    response = cliente_autenticado.get(f"{URL}participante-eol/")

    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    assert response.data == {"detalhe": "config"}


@pytest.mark.parametrize(
    "erro",
    [EolIndisponivelError("indisponivel"), EolContratoError("contrato")],
)
def test_participante_eol_retorna_erro_de_integracao(
    cliente_autenticado,
    monkeypatch,
    erro: Exception,
) -> None:
    """Falhas externas da EOL retornam HTTP 502."""

    def _consultar(
        _self: InscricaoService,
        codigo_eol: str | None,
        inscricao_uuid: str | None = None,
    ) -> ParticipanteRedeEol:
        raise erro

    monkeypatch.setattr(
        InscricaoService,
        "consultar_participante_por_eol",
        _consultar,
    )

    response = cliente_autenticado.get(f"{URL}participante-eol/")

    assert response.status_code == status.HTTP_502_BAD_GATEWAY
    assert response.data == {"detalhe": str(erro)}


def test_participante_cpf_exige_autenticacao(api_client) -> None:
    """A consulta de participante pelo CPF exige autenticação."""
    response = api_client.get(f"{URL}participante-cpf/")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_participante_cpf_devolve_a_lista(
    cliente_autenticado,
    monkeypatch,
) -> None:
    """O GET devolve os estudantes distintos e a situação da inscrição."""
    disponivel = _estudante_cpf()
    rascunho = _estudante_cpf(
        codigo_eol="7000001",
        nome_participante="OUTRO ALUNO",
        selecionavel=False,
        inscricao_uuid="11111111-1111-1111-1111-111111111111",
        status_inscricao=StatusInscricao.RASCUNHO,
        situacao=SituacaoInscricaoEstudante.RASCUNHO.label,
    )

    def _listar(
        _self: InscricaoService,
        cpf: str | None,
    ) -> tuple[EstudanteCpfResponsavel, ...]:
        assert cpf == "12345678909"
        return (disponivel, rascunho)

    monkeypatch.setattr(
        InscricaoService,
        "listar_estudantes_por_cpf_responsavel",
        _listar,
    )

    response = cliente_autenticado.get(
        f"{URL}participante-cpf/",
        {"cpf": "12345678909"},
    )

    assert response.status_code == status.HTTP_200_OK
    assert response.data == [
        {
            "codigo_eol": "6034178",
            "nome_participante": "ANNA JULIA ARAUJO SA",
            "data_nascimento": "2013-10-16",
            "inscricao_uuid": None,
            "status": None,
            "situacao": SituacaoInscricaoEstudante.DISPONIVEL.label,
            "selecionavel": True,
        },
        {
            "codigo_eol": "7000001",
            "nome_participante": "OUTRO ALUNO",
            "data_nascimento": "2013-10-16",
            "inscricao_uuid": "11111111-1111-1111-1111-111111111111",
            "status": StatusInscricao.RASCUNHO,
            "situacao": SituacaoInscricaoEstudante.RASCUNHO.label,
            "selecionavel": False,
        },
    ]


def test_participante_cpf_nao_encontrado_nao_grava(
    cliente_autenticado,
    monkeypatch,
) -> None:
    """CPF ausente na SME responde 400 e não cria inscrição."""

    def _listar(
        _self: InscricaoService,
        cpf: str | None,
    ) -> tuple[EstudanteCpfResponsavel, ...]:
        raise ValidationError({"cpf": MENSAGEM_CPF_NAO_ENCONTRADO})

    monkeypatch.setattr(
        InscricaoService,
        "listar_estudantes_por_cpf_responsavel",
        _listar,
    )

    response = cliente_autenticado.get(
        f"{URL}participante-cpf/",
        {"cpf": "000"},
    )

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert response.data == {"detalhe": MENSAGEM_CPF_NAO_ENCONTRADO}
    assert Inscricao.objects.count() == 0


def test_participante_cpf_retorna_erro_de_configuracao(
    cliente_autenticado,
    monkeypatch,
) -> None:
    """Falha de configuração da EOL retorna HTTP 500."""

    def _listar(
        _self: InscricaoService,
        cpf: str | None,
    ) -> tuple[EstudanteCpfResponsavel, ...]:
        raise EolConfigError("config")

    monkeypatch.setattr(
        InscricaoService,
        "listar_estudantes_por_cpf_responsavel",
        _listar,
    )

    response = cliente_autenticado.get(f"{URL}participante-cpf/")

    assert response.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
    assert response.data == {"detalhe": "config"}


@pytest.mark.parametrize(
    "erro",
    [EolIndisponivelError("indisponivel"), EolContratoError("contrato")],
)
def test_participante_cpf_retorna_erro_de_integracao(
    cliente_autenticado,
    monkeypatch,
    erro: Exception,
) -> None:
    """Falhas externas da EOL retornam HTTP 502."""

    def _listar(
        _self: InscricaoService,
        cpf: str | None,
    ) -> tuple[EstudanteCpfResponsavel, ...]:
        raise erro

    monkeypatch.setattr(
        InscricaoService,
        "listar_estudantes_por_cpf_responsavel",
        _listar,
    )

    response = cliente_autenticado.get(f"{URL}participante-cpf/")

    assert response.status_code == status.HTTP_502_BAD_GATEWAY
    assert response.data == {"detalhe": str(erro)}


def _estudante_cpf(
    *,
    codigo_eol: str = "6034178",
    nome_participante: str = "ANNA JULIA ARAUJO SA",
    selecionavel: bool = True,
    inscricao_uuid: str | None = None,
    status_inscricao: str | None = None,
    situacao: str = SituacaoInscricaoEstudante.DISPONIVEL.label,
) -> EstudanteCpfResponsavel:
    """Monta um estudante da listagem por CPF."""
    return EstudanteCpfResponsavel(
        codigo_eol=codigo_eol,
        nome_participante=nome_participante,
        data_nascimento="2013-10-16",
        inscricao_uuid=inscricao_uuid,
        status=status_inscricao,
        situacao=situacao,
        selecionavel=selecionavel,
    )


def test_verificar_cpf_participante_exige_autenticacao(api_client) -> None:
    """A verificação por CPF exige autenticação."""
    response = api_client.get(f"{URL}verificar-cpf-participante/")

    assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_verificar_cpf_participante_na_edicao_vigente(
    cliente_autenticado,
    edicao_factory,
    inscricao_factory,
) -> None:
    """Detecta inscrição do CPF apenas na edição ativa dentro do período."""
    with freeze_time("2026-07-10 12:00:00"):
        edicao = edicao_factory(
            data_inicio=date(2026, 7, 15),
            data_fim=date(2026, 7, 31),
            inscricoes_inicio=date(2026, 7, 1),
            inscricoes_fim=date(2026, 7, 14),
        )
        inscricao_factory(edicao=edicao, cpf_participante="123.456.789-09")

        encontrado = cliente_autenticado.get(
            f"{URL}verificar-cpf-participante/",
            {"cpf_participante": "12345678909"},
        )
        ausente = cliente_autenticado.get(
            f"{URL}verificar-cpf-participante/",
            {"cpf_participante": "98765432100"},
        )

    with freeze_time("2026-08-05 12:00:00"):
        encerrada = cliente_autenticado.get(
            f"{URL}verificar-cpf-participante/",
            {"cpf_participante": "12345678909"},
        )

    assert encontrado.status_code == status.HTTP_200_OK
    assert encontrado.data == {"possui_inscricao": True}
    assert ausente.data == {"possui_inscricao": False}
    assert encerrada.data == {"possui_inscricao": False}


def test_verificar_cpf_participante_rejeita_cpf_invalido(
    cliente_autenticado,
) -> None:
    """CPF ausente ou malformado devolve erro de validação."""
    response = cliente_autenticado.get(f"{URL}verificar-cpf-participante/")

    assert response.status_code == status.HTTP_400_BAD_REQUEST
    assert str(response.data["detalhe"]) == "Informe um CPF válido."
