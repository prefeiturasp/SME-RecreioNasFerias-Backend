const { Given, When, Then } = require('@badeball/cypress-cucumber-preprocessor')
const dados = require('../../fixtures/inscricoes_lgpd_ui.json')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const titulo = 'Declaração de ciência sobre o tratamento de Dados Pessoais'
let acaoAtual

const dialogo = () => cy.get('[role="dialog"]').filter(`:contains("${titulo}")`)
const botaoAcao = (acao) => acao === 'Salvar Rascunho' ? 'Salvar Rascunho' : 'Finalizar Inscrição'
const selecionar = (campo, texto) => {
  cy.get(`#${campo}`).click()
  cy.get('[role="option"]').contains(texto).click()
}

const simularApi = () => {
  const perfil = {
    rf: '0000000', nome: 'Usuario ficticio LGPD', cargos: [{ descricaoCargo: 'Administrador' }],
    perfis: ['USUARIO_ADMIN'], permissoes: ['core.visualizar_inscricoes_participantes', 'core.criar_inscricoes_participantes'],
  }
  cy.intercept('**/api/v1/**', (req) => {
    const path = new URL(req.url).pathname
    let body
    if (path === '/api/v1/auth/login/') body = { ...perfil, token: 'token-ficticio-ui' }
    else if (path === '/api/v1/auth/me/') body = perfil
    else if (path === '/api/v1/auth/token/refresh/') return req.reply({ statusCode: 401, body: {}, log: false })
    else if (path === '/api/v1/polos/dres/') body = [dados.dre]
    else if (path === '/api/v1/inscricoes/valores-choices/') body = dados.choices
    else if (path === '/api/v1/inscricoes/polos-elegiveis/') body = [dados.polo]
    else if (path === '/api/v1/inscricoes/participante-eol/') body = dados.participante
    else if (path === '/api/v1/inscricoes/') body = { count: 0, next: null, previous: null, results: [] }
    else return req.reply({ statusCode: 501, body: { detalhe: 'Rota nao simulada no teste LGPD' }, log: false })
    req.reply({ statusCode: 200, body, log: false })
  })
  cy.intercept('POST', '**/api/v1/inscricoes/', (req) => {
    const status = acaoAtual === 'Finalizar Inscricao' ? 'COMPLETA' : 'RASCUNHO'
    req.reply({ statusCode: 201, log: false, body: {
      ...req.body, uuid: '00000000-0000-4000-8000-000000000102',
      status, status_label: status === 'COMPLETA' ? 'Completa' : 'Rascunho',
    } })
  }).as('salvarInscricaoUi')
}

const preencherIdentificacao = () => {
  cy.get('#codigoEol').type(dados.participante.codigo_eol).blur()
  cy.get('#nomeCompleto').should('have.value', dados.participante.nome_participante)
  cy.get('#responsavelLegalRealizaInscricao-sim').click()
}

const preencherFinalizacao = () => {
  selecionar('dreCodigoEol', dados.dre.nome_dre)
  selecionar('polo', dados.polo.nome_polo)
  cy.contains('button', 'Informações por Grupo').click()
  cy.get('#podeIrEmboraSozinho-nao').click()
  cy.get('#responsavelRetirada').type('Responsavel ficticio')
  cy.get('#autorizaUsoPiscina-nao').click()
  cy.contains('button', 'Informações de Saúde').click()
  for (const campo of ['criancaComDeficiencia', 'criancaComProblemaSaude', 'medicacaoTratamentoContinuo', 'restricaoMedicamentoProntoAtendimento', 'temConvenioMedico']) cy.get(`#${campo}-nao`).click()
}

Given('que abri o cadastro de participante com API simulada para {string}', (acao) => {
  acaoAtual = acao
  simularApi()
  cy.visit('/')
  cy.get('#usuario').type('usuario-ficticio', { log: false })
  cy.get('#senha').type('senha-ficticia', { log: false })
  cy.contains('button', 'Acessar').click()
  cy.location('pathname').should('eq', '/inicio')
  cy.get('button[aria-label="Abrir menu"]').click()
  cy.contains('a', 'Inscrições de Participantes').click()
  cy.contains('button', 'Cadastrar Participante').click()
  cy.location('pathname').should('eq', '/cadastrar-participante')
  selecionar('grupo', dados.choices.grupo_inscricao[0].label)
  preencherIdentificacao()
  if (acao === 'Finalizar Inscricao') preencherFinalizacao()
})

When('solicito {string} na interface', (acao) => {
  cy.get('form').contains('button', botaoAcao(acao)).click()
  dialogo().should('be.visible')
})
When('confirmo o envio sem marcar o checkbox da declaracao', () => dialogo().contains('button', botaoAcao(acaoAtual)).click())
Then('a interface deve exigir o aceite e nao enviar a inscricao', () => {
  dialogo().should('be.visible').and('contain.text', 'Este campo é obrigatório.')
  cy.get('@salvarInscricaoUi.all').should('have.length', 0)
})
When('marco o checkbox e confirmo a declaracao', () => {
  dialogo().find('[role="checkbox"]').click().should('have.attr', 'aria-checked', 'true')
  dialogo().contains('button', botaoAcao(acaoAtual)).click()
})
Then('a interface deve enviar o aceite e apresentar o status {string}', (status) => {
  cy.wait('@salvarInscricaoUi', { log: false }).then(({ request, response }) => {
    expect((request.body.aceitou_termo_lgpd === true) === true, 'Consentimento LGPD enviado').to.be.true
    expect(response.statusCode === 201, 'response.statusCode: igualdade esperada').to.be.true
    expect(response.body.status === status, 'response.body.status: igualdade esperada').to.be.true
    if (status === 'COMPLETA') {
      expect((request.body.nome_participante === dados.participante.nome_participante) === true, 'Participante ficticio enviado').to.be.true
      expect((request.body.polo === dados.polo.uuid) === true, 'Polo ficticio enviado').to.be.true
    }
  })
  cy.location('pathname').should('eq', '/inscricoes-participantes')
  cy.contains('Sua inscrição foi salva com o status: ' + (status === 'COMPLETA' ? 'Completa' : 'Rascunho')).should('be.visible')
  cy.get('@salvarInscricaoUi.all').should('have.length', 1)
})
When('cancelo a declaracao de dados pessoais', () => dialogo().contains('button', 'Cancelar').click())
Then('devo permanecer no formulario sem enviar a inscricao', () => {
  cy.get('[role="dialog"]').should('not.exist')
  cy.location('pathname').should('eq', '/cadastrar-participante')
  cy.get('@salvarInscricaoUi.all').should('have.length', 0)
})
When('marco o checkbox e cancelo a declaracao', () => {
  dialogo().find('[role="checkbox"]').click().should('have.attr', 'aria-checked', 'true')
  dialogo().contains('button', 'Cancelar').click()
})
Then('o checkbox da declaracao deve estar desmarcado', () => {
  dialogo().find('[role="checkbox"]').should('have.attr', 'aria-checked', 'false')
  cy.get('@salvarInscricaoUi.all').should('have.length', 0)
})
