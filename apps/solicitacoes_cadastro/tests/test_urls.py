"""Testes das rotas do domínio."""

from django.urls import reverse

from apps.solicitacoes_cadastro.api.urls import urlpatterns


def test_rotas_do_router_incluem_lista_e_detalhe():
    nomes = {padrao.name for padrao in urlpatterns}

    assert "solicitacoes-nao-servidor-list" in nomes
    assert "solicitacoes-nao-servidor-detail" in nomes
    assert reverse("solicitacoes_cadastro:solicitacoes-nao-servidor-list") == (
        "/api/v1/solicitacoes-cadastro/nao-servidor/"
    )
