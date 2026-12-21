Solicitações de cadastro
========================

O app ``solicitacoes_cadastro`` recebe solicitações públicas de acesso ao
sistema feitas por pessoas que não são servidoras da rede. A solicitação é
mantida separada de ``core.Usuario``: o envio não cria usuário, sessão ou
associação a grupo/perfil. A aprovação e a reprovação ainda não fazem parte
desta implementação.

Modelo e regras
---------------

``SolicitacaoCadastroNaoServidor`` herda de ``ModeloBase`` e registra:

* nome completo, CPF e e-mail;
* código da DRE e código da unidade, além dos respectivos nomes como snapshot
  obtido da EOL;
* perfil requerido, restrito a ``USUARIO_UE`` ou ``GESTOR_POLO``;
* ``eh_servidor=False`` e status inicial ``pendente_analise``;
* UUID e timestamps de criação e atualização.

O modelo valida o CPF antes de persistir. O utilitário compartilhado em
``apps/core/utils/cpf.py`` normaliza o valor e valida os dígitos verificadores.
O CPF não pode estar associado a nenhum ``Usuario``, ativo ou inativo, nem a
outra solicitação existente. O modelo aplica a regra local de CPF e uma
constraint única no banco protege a unicidade entre solicitações inclusive em
caso de concorrência. A resposta para CPF duplicado é:

.. code-block:: text

   Já existe uma conta com este CPF
   Caso não lembre sua senha, retorne a etapa anterior e clique em “Esqueci minha senha.”

Todos os campos enviados no formulário são obrigatórios. O perfil é conferido
no serializer e nas validações do domínio. A unidade não é procurada na tabela
local de Polos: o serviço consulta os dados detalhados da unidade na EOL e
confirma que o código EOL e o código da DRE retornados correspondem aos
informados. Os nomes retornados são persistidos como snapshot, sem atualização
automática posterior.

Estrutura
---------

* ``models/solicitacao_cadastro_nao_servidor.py`` — entidade e validação local
  ao persistir;
* ``validators.py`` — validação do CPF disponível, perfil permitido, unidade
  vinculada à DRE e regras locais do modelo;
* ``services/solicitacao_cadastro_service.py`` — consulta EOL, orquestração,
  normalização dos dados e persistência;
* ``api/serializers/`` — contratos de criação, leitura e atualização;
* ``api/views/solicitacao_cadastro_nao_servidor_viewset.py`` — endpoints e
  tradução de falhas para respostas HTTP;
* ``permissions.py`` — acesso por ação e perfil RBAC;
* ``admin.py`` — listagem administrativa, filtros, pesquisa e campos de
  formulário somente leitura;
* ``migrations/0001_initial.py`` — tabela e constraint única de CPF.

API
---

Todas as rotas usam o prefixo ``/api/v1/solicitacoes-cadastro/nao-servidor/``.

.. list-table:: Endpoints
   :header-rows: 1

   * - Método e rota
     - Acesso
     - Comportamento
   * - ``POST /api/v1/solicitacoes-cadastro/nao-servidor/``
     - Público, sem autenticação
     - Valida e registra uma solicitação pendente.
   * - ``GET /api/v1/solicitacoes-cadastro/nao-servidor/``
     - ``ADMINISTRADOR_COCEU`` e ``GESTOR_DICEU``
     - Lista a fila usando a paginação padrão.
   * - ``GET /api/v1/solicitacoes-cadastro/nao-servidor/{uuid}/``
     - ``ADMINISTRADOR_COCEU`` e ``GESTOR_DICEU``
     - Recupera uma solicitação pelo UUID.
   * - ``PUT`` ou ``PATCH`` na rota de detalhe
     - Somente ``ADMINISTRADOR_COCEU``
     - Altera somente ``perfil_requerido``.

O payload público exige ``nome_completo``, ``cpf``, ``email``, ``dre_codigo``,
``unidade_codigo`` e ``perfil_requerido``. A resposta de sucesso é HTTP 201.
Erros de preenchimento retornam HTTP 400 com a mensagem genérica
``Não foi possível enviar sua solicitação. Tente novamente.`` e os erros dos
campos. CPF duplicado retorna a mensagem específica acima. Falhas na consulta
EOL retornam HTTP 502; falhas internas retornam HTTP 500, ambas com mensagem
genérica. A limitação de taxa retorna HTTP 429 com a mensagem genérica e o
intervalo de espera informado pelo DRF.

O endpoint público aplica ``ScopedRateThrottle`` com escopo
``solicitacao_nao_servidor``. O limite configurado em
``REST_FRAMEWORK.DEFAULT_THROTTLE_RATES`` é de cinco solicitações por hora.
O throttling não é aplicado às ações administrativas.

O serializer de leitura expõe UUID, dados do solicitante, DRE e unidade,
perfil requerido, indicador de servidor, status e data de criação. Os campos
de leitura não podem ser alterados pela API. Na atualização, o administrador
pode trocar o perfil entre os dois perfis permitidos; status e demais dados
não são editáveis. A API não oferece exclusão nem aprovação/reprovação.

Integração com a EOL
--------------------

Na criação, ``SolicitacaoCadastroService`` chama
``PoloService.obter_dados_unidade(codigo_eol)``. A integração usa o endpoint
``/api/v1/polos/dados-da-unidade/?codigo_eol=...`` e a solicitação só é aceita
quando o código da unidade e o da DRE retornados correspondem ao formulário.
Os nomes da unidade e da DRE retornados são gravados como snapshot. A unidade
pode não existir no cadastro local de Polos.

Administração e testes
----------------------

O Django Admin permite pesquisar e filtrar a fila; os campos da solicitação
estão configurados como somente leitura nos formulários. A exclusão pelo Admin
segue o comportamento padrão do Django. A aprovação e a reprovação serão
tratadas em outra história.

Os testes ficam em ``apps/solicitacoes_cadastro/tests/`` e cobrem modelo,
validadores, serializers, serviço, permissões, endpoints, rotas e Admin. As
factories são compartilhadas em ``apps/factories.py`` e expostas por fixtures
em ``apps/conftest.py``. A suíte do app alcançou 100% de cobertura de código.
