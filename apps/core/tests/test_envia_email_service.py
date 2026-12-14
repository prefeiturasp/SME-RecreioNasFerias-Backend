"""Testes do serviço de envio de e-mails."""

import logging

import pytest
from django.core.exceptions import ValidationError
from django.core.mail import BadHeaderError

from apps.core.services.envia_email_service import EnviaEmailService


@pytest.mark.parametrize(
    ("destinatario", "assunto"),
    [("", "Assunto"), ("destinatario@example.com", "")],
)
def test_validar_rejeita_destinatario_ou_assunto_vazio(
    destinatario: str,
    assunto: str,
) -> None:
    """Exige destinatário e assunto antes de enviar."""
    with pytest.raises(ValueError):
        EnviaEmailService.validar(destinatario, assunto)


def test_enviar_renderiza_e_envia_email_html(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Renderiza o template, configura HTML e envia a mensagem."""
    chamadas_render: list[tuple[str, dict[str, str]]] = []

    def renderizar(
        template_html: str,
        contexto: dict[str, str],
    ) -> str:
        chamadas_render.append((template_html, contexto))
        return "<p>Olá</p>"

    class EmailFalso:
        def __init__(self, **kwargs: object) -> None:
            self.kwargs = kwargs
            self.content_subtype = "plain"
            self.enviado = False
            mensagens.append(self)

        def send(self) -> None:
            self.enviado = True

    mensagens: list[EmailFalso] = []

    monkeypatch.setattr(
        "apps.core.services.envia_email_service.render_to_string",
        renderizar,
    )
    monkeypatch.setattr(
        "apps.core.services.envia_email_service.EmailMessage",
        EmailFalso,
    )
    caplog.set_level(logging.INFO)

    EnviaEmailService.enviar(
        "destinatario@example.com",
        "Boas-vindas",
        "email/boas_vindas.html",
        {"nome": "Ana"},
    )

    mensagem = mensagens[0]
    assert chamadas_render == [
        ("email/boas_vindas.html", {"nome": "Ana"}),
    ]
    assert mensagem.kwargs == {
        "subject": "Boas-vindas",
        "body": "<p>Olá</p>",
        "to": ["destinatario@example.com"],
    }
    assert mensagem.content_subtype == "html"
    assert mensagem.enviado is True
    assert "E-mail enviado com sucesso" in caplog.text


@pytest.mark.parametrize(
    "erro",
    [
        ValidationError("template inválido"),
        BadHeaderError("cabeçalho inválido"),
    ],
)
def test_enviar_converte_erros_de_validacao_e_cabecalho(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    erro: Exception,
) -> None:
    """Registra e converte falhas conhecidas para ValueError."""

    def falhar_renderizacao(
        _template_html: str,
        _contexto: dict[str, str],
    ) -> str:
        raise erro

    monkeypatch.setattr(
        "apps.core.services.envia_email_service.render_to_string",
        falhar_renderizacao,
    )
    caplog.set_level(logging.ERROR)

    with pytest.raises(ValueError, match="Erro ao enviar e-mail"):
        EnviaEmailService.enviar(
            "destinatario@example.com",
            "Assunto",
            "email/template.html",
            {},
        )

    assert "Erro ao enviar e-mail" in caplog.text


def test_enviar_converte_erro_inesperado_e_preserva_causa(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Converte falhas inesperadas para RuntimeError com a causa original."""
    erro = RuntimeError("falha no template")

    def falhar_renderizacao(
        _template_html: str,
        _contexto: dict[str, str],
    ) -> str:
        raise erro

    monkeypatch.setattr(
        "apps.core.services.envia_email_service.render_to_string",
        falhar_renderizacao,
    )
    caplog.set_level(logging.ERROR)

    with pytest.raises(
        RuntimeError,
        match="Erro inesperado ao enviar e-mail",
    ) as erro_capturado:
        EnviaEmailService.enviar(
            "destinatario@example.com",
            "Assunto",
            "email/template.html",
            {},
        )

    assert erro_capturado.value.__cause__ is erro
    assert "Erro inesperado ao enviar e-mail" in caplog.text
