const { expectSeguro: expect, validarSeguro } = require('../utils/assertions.cjs')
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
}).then(({ status, body }) => ({ status, body })).as('usuariosResponse')

Given('que autentiquei para consultar usuarios', () => autenticarNaApi().then(({ body }) => { token = body.token }))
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
  expect(payloads).to.have.property(regra)
  return solicitar('POST', '', { body: payloads[regra] })
})
When('acesso usuarios com {string} em {string} com token {string}', (metodo, rota, tipo) => {
  const rotas = { lista: '', cargos: 'cargos/', consulta: 'consulta/' }
  expect(rotas).to.have.property(rota)
  cy.clearCookies()
  return solicitar(metodo, rotas[rota], metodo === 'POST' ? { body: {} } : {}, tipo === 'ausente' ? null : 'token-invalido')
})
Then('a resposta de usuarios deve retornar {int}', (esperado) => cy.get('@usuariosResponse', { log: false }).its('status', { log: false }).should((valor) => validarSeguro(valor, 'eq', esperado)))
Then('a resposta de usuarios deve informar um erro', () => cy.get('@usuariosResponse', { log: false }).then(({ body }) => {
  expect(body).to.be.an('object').and.not.be.empty
}))
Then('a lista de usuarios deve respeitar o contrato', () => cy.get('@usuariosResponse', { log: false }).then(({ body }) => {
  expect(body).to.include.all.keys('count', 'next', 'previous', 'results')
  expect(body.count).to.be.a('number').and.at.least(0)
  expect(body.results).to.be.an('array').and.have.length.at.most(1)
  body.results.forEach((usuario) => {
    expect(usuario).to.include.all.keys('uuid', 'rf', 'nome_completo', 'email', 'cpf', 'unidade_lotacao', 'cargo', 'perfis')
    expect(usuario.uuid).to.be.a('string').and.match(/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i)
    expect(usuario.rf === null || typeof usuario.rf === 'string').to.eq(true)
    for (const campo of ['nome_completo', 'email', 'cpf', 'unidade_lotacao']) expect(usuario[campo], campo).to.be.a('string')
    expect(usuario.cargo === null || (typeof usuario.cargo === 'object' && !Array.isArray(usuario.cargo))).to.eq(true)
    expect(usuario.perfis).to.be.an('array')
    usuario.perfis.forEach((perfil) => {
      expect(perfil).to.be.an('object')
      Object.values(perfil).forEach((valor) => expect(valor).to.be.a('string'))
    })
  })
}))
