"""Formatação e anonimização de CPF."""

import re

from django.core.exceptions import ValidationError


MENSAGEM_CPF_INVALIDO = "Informe um CPF válido."


def normalizar_cpf(cpf: str | None) -> str:
    """Retorna o CPF somente com os dígitos numéricos."""
    return "".join(
        caractere for caractere in (cpf or "") if caractere.isdigit()
    )


def validar_cpf(cpf: str) -> None:
    """Valida formato e dígitos verificadores de um CPF completo."""
    if not re.fullmatch(
        r"\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2}",
        cpf,
        flags=re.ASCII,
    ):
        raise ValidationError(MENSAGEM_CPF_INVALIDO)

    digitos = normalizar_cpf(cpf)
    if len(set(digitos)) == 1:
        raise ValidationError(MENSAGEM_CPF_INVALIDO)

    for tamanho in (9, 10):
        soma = sum(
            int(digitos[indice]) * (tamanho + 1 - indice)
            for indice in range(tamanho)
        )
        verificador = (soma * 10) % 11
        if verificador == 10:
            verificador = 0
        if verificador != int(digitos[tamanho]):
            raise ValidationError(MENSAGEM_CPF_INVALIDO)

def formatar_cpf(digitos: str) -> str:
    """Aplica a pontuação ao CPF de onze dígitos."""
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


def anonimizar_cpf(cpf: str) -> str | None:
    """Anonimiza o CPF. Retorna None se incompleto ou com formato inválido."""
    cpf = cpf.strip()
    if not re.fullmatch(
        r"\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2}", cpf, flags=re.ASCII
    ):
        return None
    digitos = cpf.replace(".", "").replace("-", "")
    return f"{digitos[:3]}.XXX.XXX-{digitos[-2:]}"


def cpfs_sao_iguais(primeiro: str | None, segundo: str | None) -> bool:
    """Compara dois CPFs completos desconsiderando a pontuação."""
    primeiro, segundo = (
        (cpf or "").strip().replace(".", "").replace("-", "")
        for cpf in (primeiro, segundo)
    )
    return primeiro == segundo and bool(
        re.fullmatch(r"\d{11}", primeiro, flags=re.ASCII)
    )
