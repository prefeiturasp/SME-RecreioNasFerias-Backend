# Arquitetura

Este documento descreve a organização do repositório e as responsabilidades de
cada área. O detalhamento profundo de domínios e integrações deve evoluir em
`docs/dominios/`, para evitar repetição nas páginas gerais.

## Princípio adotado

O projeto segue uma organização orientada por domínio, com um monolito Django
na raiz e isolamento explícito das integrações externas.

Na prática, isso significa:

- `core` concentra o que é compartilhado pelo sistema
- cada domínio principal evolui em seu próprio app Django
- integrações externas ficam em `apps/integracoes/`
- `config/`, `requirements/` e `scripts/` tratam configuração e runtime, não
  regra de negócio

## Estrutura principal

```text
.
|-- apps/
|   |-- core/
|   |-- edicoes/
|   |-- definicoes_polos/
|   |-- inscricoes/
|   |-- solicitacoes_cadastro/
|   |-- polos/
|   `-- integracoes/
|       |-- coresso/
|       `-- eol/
|-- config/
|-- docs/
|-- requirements/
|-- scripts/
`-- testes/
```

## Responsabilidades por área

| Área | Papel no projeto |
| --- | --- |
| `apps/core/` | infraestrutura compartilhada, autenticação, modelos base, usuário local e healthcheck |
| `apps/edicoes/` | domínio de edições |
| `apps/inscricoes/` | inscrições e participantes |
| `apps/polos/` | domínio de polos |
| `apps/definicoes_polos/` | participação de polos em edições |
| `apps/solicitacoes_cadastro/` | solicitações públicas de acesso de não servidores e fila administrativa |
| `apps/integracoes/` | bordas externas, como CoreSSO e EOL |
| `config/` | settings, URLs, ASGI e WSGI |
| `scripts/` | entrypoints e bootstrap dos containers |
| `requirements/` | dependências separadas por ambiente |
| `docs/` | documentação geral e navegação Sphinx |
| `testes/` | espaço reservado para E2E, smoke ou BDD |

As páginas gerais desta documentação devem responder rápido três perguntas:

- como o repositório está organizado
- como o projeto sobe e é validado
- quais configurações variam por ambiente

Quando um assunto exigir fluxo detalhado, contrato externo ou regra mais
específica, o aprofundamento deve acontecer em `docs/dominios/`.

## Core

O app `core` reúne o que hoje é transversal ao sistema.

Nesta etapa ele concentra:

- autenticação institucional via CoreSSO com sessão JWT local
- usuário local e vínculo ao cargo permitido autorizado
- grupos e permissões RBAC compartilhados pelos domínios
- auditoria simples de login
- infraestrutura compartilhada para histórico de alterações dos modelos
- healthcheck e contratos HTTP de autenticação
- tradução centralizada de exceções REST para respostas mais consistentes

Os pontos centrais do fluxo atual ficam distribuídos em:

- `apps/core/services/auth_service.py`
- `apps/core/authentication.py`
- `apps/core/api/serializers/auth_serializer.py`
- `apps/core/api/views/auth.py`
- `apps/core/models/identidade.py`
- `apps/core/permission_catalog.py`
- `apps/core/migrations/0005_permissionamento_customizado.py`

O RBAC usa os modelos nativos `Group` e `Permission`. Os ViewSets aplicam as
permissões por ação, e os cargos do CoreSSO continuam sendo a condição para o
login institucional. O catálogo dos perfis está disponível em
`GET /api/v1/perfis/`; a resposta de `GET /api/v1/auth/me/` também informa os
grupos e as permissões efetivas do usuário. Veja
`docs/dominios/permissionamento/index.rst` para a matriz e as regras.

O histórico de alterações usa `django-auditlog` para registrar mudanças e
serviços de `apps/core` para enriquecer e formatar os registros. Atualmente,
somente o domínio de Inscrições registra esse histórico e expõe sua consulta;
o aprofundamento do fluxo, do contrato e das permissões está em
`docs/dominios/inscricoes/index.rst`.

## Apps de domínio

`edicoes`, `definicoes_polos`, `polos`, `inscricoes` e
`solicitacoes_cadastro` organizam o domínio em `api/`, `models/`, `services/`,
testes e migrations. As solicitações de cadastro usam uma entidade própria,
separada de `core.Usuario`, e consultam dados individuais da unidade na EOL.
O domínio de polos também popula unidades diretas a partir da EOL em
`POST /api/v1/polos/popular/`.

O envio de solicitação de não servidor é público e protegido por throttling; a
fila e o detalhe são consultáveis por `ADMINISTRADOR_COCEU` e `GESTOR_DICEU`,
enquanto apenas `ADMINISTRADOR_COCEU` pode alterar o perfil requerido. As
regras e o contrato estão detalhados em
`docs/dominios/solicitacoes_cadastro/index.rst`.

Quando esses domínios crescerem, o detalhamento arquitetural deve evoluir em
`docs/dominios/` em vez de inflar esta página.

Em outras palavras: esta página explica a forma do sistema; a árvore de
domínios explica o conteúdo específico de cada área.

## Integrações externas

As integrações ficam separadas do domínio de negócio e seguem uma organização
hexagonal simples.

Estrutura típica:

| Arquivo | Responsabilidade |
| --- | --- |
| `port.py` | contrato público consumido pelo restante da aplicação |
| `adapter.py` | adaptação entre contrato interno e client externo |
| `client.py` | acesso HTTP ao serviço remoto |
| `exceptions.py` | exceções específicas da integração |
| `tests/` | testes da borda de integração |

Estado atual:

- `apps/integracoes/coresso/` já executa o login real e normaliza o payload
- `apps/integracoes/eol/` já consome os endpoints de escolas da integração EOL,
  normalizando, filtrando e enriquecendo as unidades elegíveis ao Recreio

## Regras de organização

- `config/` configura a aplicação inteira, mas não recebe regra de negócio
- `core` não deve virar depósito genérico de código por conveniência
- regra de negócio nova deve nascer no app de domínio correspondente
- chamadas HTTP externas e contratos remotos devem permanecer em
  `apps/integracoes/`
- testes devem ficar o mais perto possível do código que exercitam

## Documentação

- `README.md` cobre onboarding rápido e comandos do dia a dia
- `docs/` cobre visão geral, configuração e operação
- `docs/dominios/` cobre aprofundamento por domínio e integração
