const { preservarResposta, processarResposta } = require('../utils/dados-operacionais.cjs')
const { obterToken } = require('../utils/sessao.cjs')
const { ehObjeto, estaVazio } = require('../utils/contratos.cjs')
const { diagnosticarUsuarios } = require('../utils/contratos-identidade.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { Given, When, Then, Before } = require('@badeball/cypress-cucumber-preprocessor')
const { autenticarNaApi } = require('./autenticacao.cjs')
let token

Before({ tags: '@usuarios' }, () => { token = null })


const solicitar = (method, path = '', options = {}, credencial = token) => cy.request({
  method,
  url: `${Cypress.env('api_base_url').replace(/\/$/, '')}/api/v1/servidores/${path}`,
  ...(credencial ? { headers: { Authorization: `Bearer ${credencial}` } } : {}),
  failOnStatusCode: false,
  log: false,
  ...options,
}).then(preservarResposta).then(processarResposta(({ status, body }) => ({
  status, erroInformado: ehObjeto(body) && !estaVazio(body), validacoes: diagnosticarUsuarios(body),
}))).as('usuariosResponse')

Given('que autentiquei para consultar usuarios', () => autenticarNaApi().then(processarResposta(() => { token = obterToken() })))
When('consulto a lista de usuarios', () => solicitar('GET', '', { qs: { page_size: 1 } }))
When('consulto um servidor sem RF', () => solicitar('GET', 'consulta/'))
When('envio cadastro de usuario com {string}', (regra) => {
  const payloads = {
    'campos ausentes': {},
    'RF ausente': { tipo_perfil: 'USUARIO_UE' },
    'perfil ausente': { rf: '0000000' },
    'perfil invalido': { rf: '0000000', tipo_perfil: 'INVALIDO' },
    'RF longo': { rf: '1'.repeat(33), tipo_perfil: 'USUARIO_UE' },
  }
  expect(payloads != null && Object.hasOwn(payloads, regra), 'payloads: chave mapeada').to.be.true
  return solicitar('POST', '', { body: payloads[regra] })
})
When('acesso usuarios com {string} em {string} com token {string}', (metodo, rota, tipo) => {
  const rotas = { lista: '', cargos: 'cargos/', consulta: 'consulta/' }
  expect(rotas != null && Object.hasOwn(rotas, rota), 'rotas: chave mapeada').to.be.true
  cy.clearCookies()
  return solicitar(metodo, rotas[rota], metodo === 'POST' ? { body: {} } : {}, tipo === 'ausente' ? null : 'token-invalido')
})
Then('a resposta de usuarios deve retornar {int}', (esperado) => cy.get('@usuariosResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === esperado, 'Contrato da API: igualdade esperada').to.be.true)))
Then('a resposta de usuarios deve informar um erro', () => cy.get('@usuariosResponse', { log: false }).then(processarResposta(({ erroInformado }) => {
  expect(erroInformado, 'Resposta deve informar um erro').to.be.true
})))
Then('a lista de usuarios deve respeitar o contrato', () => cy.get('@usuariosResponse', { log: false }).then(processarResposta(({ validacoes }) => {
  validacoes.forEach(({ regra, valido }) => expect(valido, regra).to.be.true)
})))
