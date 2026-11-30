"""Formatação e anonimização de CPF."""

import re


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
