const { preservarResposta, processarResposta } = require('../utils/dados-operacionais.cjs')
const { ehObjeto, estaVazio, mesmosMembros } = require('../utils/contratos.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { When, Then } = require('@badeball/cypress-cucumber-preprocessor')

const consultarHealthcheck = (method = 'GET', headers = {}) => {
	const apiBaseUrl = (Cypress.env('api_base_url') || Cypress.config('baseUrl')).replace(/\/$/, '')

	cy.clearCookies()
	return cy.request({
		method,
		url: `${apiBaseUrl}/api/v1/health/`,
		failOnStatusCode: false, log: false,
		followRedirect: false,
		headers: { Accept: 'application/json', ...headers },
	}).then(preservarResposta).as('healthResponse')
}

When('eu consulto o healthcheck da infraestrutura', () => consultarHealthcheck())
When('eu consulto o healthcheck com token invalido', () => consultarHealthcheck('GET', { Authorization: 'Bearer token-invalido' }))
When('eu consulto o healthcheck usando {string}', (metodo) => consultarHealthcheck(metodo))

Then('a API deve responder ao healthcheck com status 200', () => {
	cy.get('@healthResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true))
})

Then('a qualidade da aplicacao deve ser ok', () => {
	cy.get('@healthResponse', { log: false }).then(processarResposta((resposta) => resposta["body"]["status"])).should(processarResposta((valor) => expect(valor === 'ok', 'Contrato da API: igualdade esperada').to.be.true))
})

const validarJson = (response) => {
	expect(
	  typeof response.headers['content-type'] === 'string' && /^application\/json(?:\s*;|$)/i.test(response.headers['content-type']),
	  'resposta: formato valido'
	).to.be.true
	expect(ehObjeto(response.body), 'response.body: tipo object').to.be.true
}

Then('o healthcheck deve retornar o contrato JSON esperado', () => {
	cy.get('@healthResponse', { log: false }).then(processarResposta((response) => {
		validarJson(response)
		expect(Cypress._.isEqual(response.body, { status: 'ok' }), 'response.body: igualdade esperada').to.be.true
	}))
})

Then('o healthcheck nao deve retornar corpo', () => {
	cy.get('@healthResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(estaVazio(valor), 'Contrato da API: vazio').to.be.true))
})

Then('o healthcheck deve permitir apenas GET HEAD e OPTIONS', () => {
	cy.get('@healthResponse', { log: false }).then(processarResposta((response) => {
		expect(typeof response.headers.allow === 'string', 'Cabecalho Allow').to.be.true
		const metodos = response.headers.allow.split(',').map((metodo) => metodo.trim().toUpperCase())
		expect(mesmosMembros(metodos, ['GET', 'HEAD', 'OPTIONS']), 'metodos: mesmos elementos esperados').to.be.true
	}))
})

Then('o healthcheck deve rejeitar o metodo com status 405', () => {
	cy.get('@healthResponse', { log: false }).then(processarResposta((response) => {
		expect(response.status === 405, 'HTTP esperado: 405').to.be.true
	}))
})

Then('o healthcheck deve informar o erro em JSON', () => {
	cy.get('@healthResponse', { log: false }).then(processarResposta((response) => {
		validarJson(response)
		expect(Cypress._.isEqual(response.body, { detalhe: 'Metodo nao permitido.' }), 'response.body: igualdade esperada').to.be.true
	}))
})

