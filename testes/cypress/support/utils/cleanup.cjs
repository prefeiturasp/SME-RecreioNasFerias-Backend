const { extrairCriados } = require('./cleanup-records.cjs')

const normalizar = (args) => {
  if (typeof args[0] === 'object') return { method: 'GET', ...args[0] }
  if (typeof args[1] === 'string') return { method: args[0], url: args[1], body: args[2] }
  return { method: 'GET', url: args[0], body: args[1] }
}

Cypress.Commands.overwrite('request', (original, ...args) => {
  const opcoes = normalizar(args)
  return cy.then({ log: false }, () => original(...args)).then((response) => {
    const registros = extrairCriados({
      method: opcoes.method,
      url: opcoes.url,
      status: response.status,
      body: response.body,
      payload: opcoes.body,
    }, Cypress.env('api_base_url'))
    if (!registros.length) return response
    const authorization = Object.entries(opcoes.headers || {}).find(([nome]) => nome.toLowerCase() === 'authorization')?.[1]
    return cy.task('registrarDadosAutomacao', { registros, authorization }, { log: false }).then(() => response)
  })
})
