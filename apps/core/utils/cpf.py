"""Normalização, formatação e mascaramento de CPF."""

import re


def extrair_digitos_cpf(cpf: str) -> str:
    """Retorna os dígitos de um CPF completo, com ou sem pontuação."""
    cpf = cpf.strip()
    if not re.fullmatch(
        r"[0-9]{11}|[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}", cpf
    ):
        return ""
    return cpf.replace(".", "").replace("-", "")


def formatar_cpf(digitos: str) -> str:
    """Aplica a pontuação ao CPF de onze dígitos."""
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


def mascarar_cpf(cpf: str) -> str | None:
    """Mascara os seis dígitos centrais ou retorna None sem CPF completo."""
    digitos = extrair_digitos_cpf(cpf)
    if not digitos:
        return None
    return f"{digitos[:3]}.XXX.XXX-{digitos[-2:]}"
