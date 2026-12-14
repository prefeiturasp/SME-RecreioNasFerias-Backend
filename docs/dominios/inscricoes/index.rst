Inscrições
==========

Este domínio é responsável pelo cadastro e pela gestão das inscrições de
participantes no programa Recreio nas Férias. A inscrição reúne as
informações básicas do participante, o grupo, o tipo de estudante, o polo e,
na criação, a edição vigente vinculada automaticamente.

Visão resumida
--------------

- endpoint base: ``/api/v1/inscricoes/``
- entidade principal: ``Inscricao``
- serviço: ``InscricaoService``
- histórico de alterações: ``GET /api/v1/inscricoes/<uuid>/historico/``
- acesso: permissões RBAC por ação; Usuário UE pode criar, visualizar e editar
  inscrições de participantes
- identificação pública: UUID
- novas inscrições: vínculo automático com a edição que está com inscrições
  abertas; registros legados podem permanecer sem edição

Modelo e choices
----------------

O domínio utiliza uma única entidade lógica para o cadastro completo. Os
campos de saúde e informações por grupo poderão ser adicionados ao mesmo
modelo em etapas posteriores.

Os principais campos são:

- ``tipo_estudante`` e ``grupo``
- ``codigo_eol`` e ``cpf``
- ``nome_participante`` e ``data_nascimento``
- ``responsavel_nome`` e ``responsavel_nome_social``
- ``cep``, ``tipo_logradouro``, ``logradouro``, ``numero``, ``complemento``,
  ``bairro`` e ``cidade``
- ``telefone_contato_1``, ``telefone_contato_2`` e ``email``
- ``dre_codigo_eol`` e ``dre_nome``
- ``polo`` e ``edicao``
- ``status``

Os choices de grupo são:

- ``BERCARIO_I`` — Berçário I
- ``BERCARIO_II`` — Berçário II
- ``MINI_GRUPO_I`` — Mini Grupo I
- ``MINI_GRUPO_II`` — Mini Grupo II
- ``QUATRO_A_5_ANOS`` — 4 a 5 anos
- ``SEIS_A_10_ANOS`` — 6 a 10 anos
- ``ONZE_A_14_ANOS`` — 11 a 14 anos


Os tipos de estudante são ``ESTUDANTE_DA_REDE`` e
``ESTUDANTE_EXTERNO``. Os status são ``RASCUNHO``, ``COMPLETA`` e
``CANCELADA``.

Regras de negócio
-----------------

Uma inscrição é considerada ``COMPLETA`` quando os seguintes dados estão
preenchidos:

- tipo de estudante e grupo;
- nome do participante e data de nascimento;
- nome do responsável;
- CEP, tipo de logradouro, logradouro, número, bairro e cidade;
- telefone de contato/emergência 1 e e-mail;
- DRE, polo e edição vinculada.

O Código EOL é obrigatório para estudante da rede. O CPF é obrigatório para
estudante externo. Para a rede, a inscrição também só fica completa com
unidade educacional, código EOL da unidade, tipo da unidade, saída,
responsável pela retirada e autorização da piscina. Estudante externo não
exige esses campos. A ausência de qualquer dado obrigatório mantém ou reverte
a inscrição para ``RASCUNHO``.

Na criação, a edição é vinculada automaticamente à edição cujo período de
inscrições inclui a data atual, considerando os limites inicial e final. Se
não houver edição com inscrições abertas, a criação retorna erro de validação.
O cliente não escolhe nem altera a edição pelo payload. Atualizações preservam
o vínculo existente; inscrições legadas sem edição não recebem vínculo
automático durante a atualização.

Berçário I/II e Mini Grupo I/II só podem ser utilizados por estudantes da
rede. Os grupos ``QUATRO_A_5_ANOS``, ``SEIS_A_10_ANOS`` e ``ONZE_A_14_ANOS`` 
podem ser utilizados por estudantes da rede ou externos.

A unicidade lógica é validada dentro do polo:

- um Código EOL informado não pode se repetir no mesmo polo;
- um CPF informado não pode se repetir no mesmo polo;
- valores ausentes não participam da validação de duplicidade.

O polo selecionado precisa estar atualmente ativo e ter sido classificado
como ``oficial`` ao menos uma vez em ``DefinicaoPolo``. Essa elegibilidade é
histórica quanto ao tipo, mas considera o status atual do polo. A DRE
informada deve corresponder à DRE cadastrada no polo.

O status ``CANCELADA`` é definido somente por ação manual e permanece até a
ação explícita de reativação. A reativação recalcula o status como
``COMPLETA`` ou ``RASCUNHO`` conforme os dados existentes.

Serializers
-----------

``InscricaoInformacoesBasicasSerializer``
    Contrato de criação e atualização das informações básicas. Recebe o UUID
    do polo; a edição é atribuída automaticamente na criação.

``InscricaoListagemSerializer``
    Retorna os campos usados na listagem, incluindo ``polo_nome``, edição
    resumida (``uuid`` e ``nome``) e os labels amigáveis dos choices.

``InscricaoDetalheSerializer``
    Serializer somente leitura para o detalhe. O campo ``polo`` utiliza
    ``PoloResumoSerializer`` e retorna ``uuid`` e ``nome_polo``. O campo
    ``edicao`` utiliza ``EdicaoResumoSerializer`` e retorna ``uuid`` e
    ``nome``.

``PoloElegivelSerializer``
    Retorna os dados de polos que podem ser selecionados no cadastro.

``ParticipanteRedeSerializer``
    Define a resposta das consultas de participante da EOL para preencher o
    formulário, incluindo ``tipo_logradouro``.

Todos os serializers de inscrição que exibem choices também retornam:
``tipo_estudante_label``, ``grupo_label`` e ``status_label``. Esses valores
são derivados dos métodos ``get_*_display()`` gerados pelo Django.

O endpoint ``valores-choices`` fornece os valores técnicos e labels de grupo,
tipo de estudante e status para montagem de componentes no Front.

Contrato HTTP
-------------

``GET /api/v1/inscricoes/``
    Lista inscrições. Os filtros são combinados com ``AND`` e incluem
    ``tipo_estudante``, ``polo``, ``codigo_eol``, ``cpf``,
    ``nome_participante``, ``grupo`` e ``status``.

``POST /api/v1/inscricoes/``
    Cria uma inscrição e associa a edição com inscrições abertas na data
    atual. A criação falha com erro de validação se não houver edição vigente.
    O status não é controlado pelo cliente; o modelo o deriva do conteúdo
    informado, incluindo a presença da edição vinculada.

``GET /api/v1/inscricoes/<uuid>/``
    Retorna o detalhe da inscrição, com nomes resumidos de polo e edição.

``GET /api/v1/inscricoes/<uuid>/historico/``
    Retorna o histórico paginado de alterações da inscrição. O endpoint exige
    autenticação e associação ao perfil ``ADMINISTRADOR_COCEU`` ou
    ``GESTOR_DICEU``. A consulta continua disponível depois da exclusão física
    da inscrição, usando o UUID público registrado nos metadados do log.

``PUT`` e ``PATCH``
    Atualizam a inscrição por meio do ``InscricaoService``. Campos protegidos
    como UUID, status, ativo e edição não são aceitos como controle pelo
    cliente; o vínculo da edição é preservado.

``DELETE /api/v1/inscricoes/<uuid>/``
    Remove fisicamente a inscrição.

``POST /api/v1/inscricoes/<uuid>/cancelar/``
    Executa o cancelamento manual.

``POST /api/v1/inscricoes/<uuid>/reativar/``
    Reativa a inscrição e recalcula seu status.

``GET /api/v1/inscricoes/polos-elegiveis/``
    Lista polos ativos que já foram oficiais. Aceita o filtro opcional
    ``dre_codigo_eol`` e os parâmetros de paginação compartilhados.

``GET /api/v1/inscricoes/valores-choices/``
    Retorna listas com ``value`` e ``label`` para os choices do domínio.

Formato do histórico
--------------------

O registro é produzido pelo ``django-auditlog`` e formatado pelos serviços
compartilhados de ``apps/core``. O ``InscricaoService`` define os metadados do
alvo antes de salvar uma nova inscrição e associa cada operação a um UUID de
operação. São identificadas inclusões, alterações, cancelamentos, reativações
e exclusões; cancelamento e reativação sem mudança efetiva não criam evento.
Exclusões feitas fora do service também tentam recuperar os metadados do
snapshot serializado pelo auditlog.

Cada item contém a identificação da operação, tipo e label, data e hora,
identificação do usuário e perfis, metadados da inscrição e a lista de campos
alterados (campo, label, valor anterior e valor posterior). O serializer da
inscrição aceita metadados do participante ausentes em logs antigos ou
incompletos. O campo ``id`` do modelo e os timestamps ``criado_em`` e
``atualizado_em`` são omitidos da lista exibida; os demais campos registrados,
inclusive dados pessoais e de saúde, fazem parte do histórico retornado.

Para preservar o texto visto no momento da alteração, labels de ``choices`` e
valores de relacionamentos ForeignKey são armazenados em ``additional_data``
do LogEntry. Na leitura, esses rótulos históricos são priorizados, com fallback
para os labels atuais quando não houver snapshot.

O ``django-auditlog`` é configurado em ``config/settings.py`` e a inscrição é
registrada no ``ready()`` de ``InscricoesConfig``. O serviço compartilhado em
``apps/core/services/auditoria_service.py`` enriquece os LogEntries e formata
as alterações; ``apps/inscricoes/services/inscricao_service.py`` implementa a
consulta específica por objeto ou UUID, inclusive após exclusão.

Status e persistência
---------------------

O cálculo do status ocorre no ``save()`` do modelo. A criação e a atualização
passam pelo service, que mantém a orquestração e as transações fora da camada
HTTP. ``refresh_from_db()`` é utilizado antes de atualizar, cancelar ou
reativar uma inscrição para trabalhar com o estado persistido mais recente.

O domínio usa ``select_related`` para carregar polo e edição nas consultas de
listagem e detalhe. A coluna da edição permanece anulável para preservar os
registros legados, mas novas inscrições exigem uma edição com inscrições
abertas e o vínculo é atribuído pelo service. Atualizações não atribuem edição
a registros legados sem vínculo.

Testes
------

Os testes ficam em ``apps/inscricoes/tests/``:

- ``test_admin.py`` — registro e formulário do Admin;
- ``test_models.py`` — defaults, status, completude e representação;
- ``test_serializers.py`` — contratos básicos, listagem, detalhe e polos;
- ``test_services.py`` — criação, atualização, filtros, cancelamento,
  reativação, polos elegíveis e consultas ao histórico;
- ``test_validators.py`` — completude, unicidade, DRE, polo e grupo/tipo;
- ``test_views.py`` — autenticação, CRUD, filtros, actions, choices,
  paginação, falhas EOL e resposta paginada do histórico;

Os testes da infraestrutura compartilhada de auditoria ficam em
``apps/core/tests/test_auditoria.py``.

As factories e fixtures são compartilhadas em ``apps/factories.py`` e
``apps/conftest.py``. O domínio possui 100% de cobertura de statements e
branches.
