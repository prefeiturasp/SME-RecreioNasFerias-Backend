require('../../cypress/support/e2e.js')
﻿let refreshDisponivel = false
Cypress.Commands.overwrite('clearCookies', (original, ...args) => { refreshDisponivel = false; return original(...args) })
Cypress.Commands.overwrite('request', (original, options) => {
  const path = new URL(options.url).pathname
  let status = 200, body = {}
  if (path.endsWith('/auth/login/')) {
    if (!options.body?.login || !options.body?.senha) status = 400
    else if (options.body.login !== 'usuario-ficticio' || options.body.senha !== 'senha-ficticia') status = 401
    else { refreshDisponivel = true; body = { token: 'token-ficticio-operacional', nome: 'Nome ficticio privado' } }
  } else if (path.endsWith('/auth/logout/')) {
    status = 204
    if (options.headers?.Authorization === 'Bearer token-ficticio-operacional') refreshDisponivel = false
  } else if (path.endsWith('/auth/token/refresh/')) {
    if (options.body?.refresh) status = 401
    else if (!refreshDisponivel) status = 400
    else body = { token: 'token-ficticio-renovado' }
  } else if (path.endsWith('/auth/token/verify/')) {
    status = !options.body?.token ? 400 : options.body.token === 'token-ficticio-operacional' ? 200 : 401
  } else if (path.endsWith('/auth/me/')) {
    status = ['Bearer token-ficticio-operacional', 'Bearer token-ficticio-renovado'].includes(options.headers?.Authorization) ? 200 : 401
    body = status === 200 ? { nome: 'Nome ficticio privado', rf: '0000000' } : {}
  } else throw new Error('Rota fora do teste simulado de autenticacao')
  return Cypress.Promise.resolve({ status, body, headers: { 'content-type': 'application/json', 'set-cookie': 'cookie-ficticio-privado' } })
})


afterEach(() => {
  const aliases = Cypress.state('aliases') || {}
  expect(!Object.hasOwn(aliases, 'authToken'), 'Token nao deve ser um alias').to.be.true
  for (const nome of Object.keys(aliases)) cy.get('@' + nome, { log: false }).then((resumo) => {
    const serializado = JSON.stringify(resumo)
    for (const segredo of ['token-ficticio-operacional', 'token-ficticio-renovado', 'cookie-ficticio-privado', 'Nome ficticio privado']) {
      expect(!serializado.includes(segredo), 'Alias ' + nome + ' sem credencial ou dado pessoal').to.be.true
    }
  })
})
