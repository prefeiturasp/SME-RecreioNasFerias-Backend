"""Normalização, formatação e mascaramento de CPF."""

import re


def remover_pontuacao_cpf(cpf: str) -> str:
    """Remove a pontuação da máscara de CPF."""
    return cpf.replace(".", "").replace("-", "")


def extrair_digitos_cpf(cpf: str) -> str:
    """Retorna os dígitos de um CPF completo, com ou sem pontuação."""
    cpf = cpf.strip()
    if not re.fullmatch(
        r"\d{11}|\d{3}\.\d{3}\.\d{3}-\d{2}", cpf, flags=re.ASCII
    ):
        return ""
    return remover_pontuacao_cpf(cpf)


def formatar_cpf(digitos: str) -> str:
    """Aplica a pontuação ao CPF de onze dígitos."""
    return f"{digitos[:3]}.{digitos[3:6]}.{digitos[6:9]}-{digitos[9:]}"


def mascarar_cpf(cpf: str) -> str | None:
    """Mascara os seis dígitos centrais ou retorna None sem CPF completo."""
    digitos = extrair_digitos_cpf(cpf)
    if not digitos:
        return None
    return f"{digitos[:3]}.XXX.XXX-{digitos[-2:]}"
