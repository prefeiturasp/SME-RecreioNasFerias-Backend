let interceptador
const overwrite = Cypress.Commands.overwrite
Cypress.Commands.overwrite = (nome, callback) => { interceptador = callback }
require('../../cypress/support/utils/cleanup.cjs')
Cypress.Commands.overwrite = overwrite

Cypress.Commands.overwrite('request', (original, ...args) => interceptador(() => Cypress.Promise.resolve({
  status: 201,
  body: { uuid: '00000000-0000-4000-8000-000000000001' },
}), ...args))

describe('Registro da limpeza na fila real do Cypress', () => {
  it('registra a criacao sem misturar a Promise interna com cy.task', () => {
    cy.request({
      method: 'POST',
      url: 'https://qa-recreionasferias.sme.prefeitura.sp.gov.br/api/v1/polos/',
      headers: { Authorization: 'Bearer ficticio' },
    }).then((response) => {
      expect(response.status).to.equal(201)
      expect(response.body.uuid).to.equal('00000000-0000-4000-8000-000000000001')
    })
    cy.task('quantidadeRegistrada').should('eq', 1)
  })
})
