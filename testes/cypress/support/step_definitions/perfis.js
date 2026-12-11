const { resumirResposta } = require('../utils/resposta.cjs')
const { diagnosticarPerfis } = require('../utils/contratos-identidade.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { Given, When, Then, Before } = require('@badeball/cypress-cucumber-preprocessor')
const { autenticarNaApi } = require('./autenticacao.cjs')
let token

Before({ tags: '@perfis' }, () => { token = null })

const consultar = (credencial) => cy.request({
  url: Cypress.env('api_base_url').replace(/\/$/, '') + '/api/v1/perfis/',
  ...(credencial ? { headers: { Authorization: 'Bearer ' + credencial } } : {}), failOnStatusCode: false, log: false,
}).then(resumirResposta).then(({ status, body }) => ({ status, validacoes: diagnosticarPerfis(body) })).as('perfisResponse')
Given('que autentiquei para consultar perfis', () => autenticarNaApi().then(({ body }) => { token = body.token }))
When('consulto a lista de perfis', () => consultar(token))
When('consulto perfis com token {string}', (tipo) => { cy.clearCookies(); return consultar(tipo === 'ausente' ? null : 'token-invalido') })
Then('a consulta de perfis deve retornar {int}', (status) => cy.get('@perfisResponse', { log: false }).its('status', { log: false }).should((valor) => expect(valor === status, 'Contrato da API: igualdade esperada').to.be.true))
Then('os perfis e permissoes devem respeitar o contrato', () => cy.get('@perfisResponse', { log: false }).then(({ validacoes }) => {
  validacoes.forEach(({ regra, valido }) => expect(valido, regra).to.be.true)
}))
