const { preservarResposta, processarResposta, limparDadosOperacionais } = require('../utils/dados-operacionais.cjs')
const { definirToken, obterToken, definirTokenRenovado, obterTokenRenovado, limparSessao } = require('../utils/sessao.cjs')
const { resumirResposta } = require('../utils/resposta.cjs')
const { ehObjeto, estaVazio } = require('../utils/contratos.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { Given, When, Then, Before } = require('@badeball/cypress-cucumber-preprocessor')


Before(() => { limparSessao(); limparDadosOperacionais() })

const validarToken = (token) => {
  expect((typeof token === 'string' && token.trim().length > 0) === true, 'token de acesso foi informado').to.be.true
}


const validarStatusLogin = (response, statusEsperado) => {
	const diagnostico = response.status === 502
		? 'POST /api/v1/auth/login/ retornou HTTP 502. Verifique os logs do backend e do gateway e a integracao com o Coresso.'
		: `POST /api/v1/auth/login/: esperado HTTP ${statusEsperado}, recebido HTTP ${response.status}`
	expect(response.status === statusEsperado, diagnostico).to.be.true
	return response
}

const autenticarNaApi = () => {
	const configuredApiBaseUrl = Cypress.env('api_base_url')
	const usuario = Cypress.env('api_usuario')
	const senha = Cypress.env('api_senha')

	if (!configuredApiBaseUrl) {
		throw new Error('Configure API_BASE_URL em tests/.env com a URL do backend.')
	}

	return cy.request({
		method: 'POST',
		url: `${configuredApiBaseUrl.replace(/\/$/, '')}/api/v1/auth/login/`,
		body: {
			login: usuario,
			senha,
		},
		failOnStatusCode: false, log: false,
	}).then(processarResposta((response) => {
    validarStatusLogin(response, 200)
    validarToken(response.body.token)
    definirToken(response.body.token)
    return resumirResposta(response)
  }))
}

When('eu envio as credenciais para o login institucional', () => {
	autenticarNaApi().as('loginResponse')
})

Then('a API deve responder com status 200', () => {
	cy.get('@loginResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true))
})

Then('a resposta deve conter um token JWT', () => {
	cy.get('@loginResponse', { log: false }).then(processarResposta(({ body }) => expect(body.tokenInformado, 'Token informado na resposta').to.be.true))
})

When('eu envio credenciais invalidas para o login institucional', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.request({
		method: 'POST',
		url: `${apiBaseUrl}/api/v1/auth/login/`,
		body: {
			login: 'usuario-inexistente',
			senha: 'senha-invalida',
		},
		failOnStatusCode: false, log: false,
	}).then(resumirResposta).as('loginErrorResponse')
})

When('eu envio um payload invalido para o login institucional', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.request({
		method: 'POST',
		url: `${apiBaseUrl}/api/v1/auth/login/`,
		body: {},
		failOnStatusCode: false, log: false,
	}).then(resumirResposta).as('loginErrorResponse')
})

Then('a API deve responder ao login com status 401', () => {
	cy.get('@loginErrorResponse', { log: false }).then(processarResposta((response) => validarStatusLogin(response, 401)))
})

Then('a API deve responder ao login com status 400', () => {
	cy.get('@loginErrorResponse', { log: false }).then(processarResposta((response) => validarStatusLogin(response, 400)))
})

Given('que estou autenticado na API', () => {
	autenticarNaApi()
})

When('eu envio a requisicao de logout institucional', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
			method: 'POST',
			url: `${apiBaseUrl}/api/v1/auth/logout/`,
			headers: {
				Authorization: `Bearer ${token}`,
			},
			failOnStatusCode: false, log: false,
		}).then(resumirResposta).as('logoutResponse')
	 }))
})

Then('a API deve responder ao logout com status 204', () => {
	cy.get('@logoutResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
})

When('eu envio a requisicao de logout sem token', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.request({
		method: 'POST',
		url: `${apiBaseUrl}/api/v1/auth/logout/`,
		failOnStatusCode: false, log: false,
	}).then(resumirResposta).as('logoutErrorResponse')
})

When('eu envio a requisicao de logout com token invalido', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.request({
		method: 'POST',
		url: `${apiBaseUrl}/api/v1/auth/logout/`,
		headers: { Authorization: 'Bearer token-invalido' },
		failOnStatusCode: false, log: false,
	}).then(resumirResposta).as('logoutErrorResponse')
})

Then('a API deve responder ao logout sem token com status 204', () => {
	cy.get('@logoutErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
})

Then('a API deve responder ao logout com token invalido com status 204', () => {
	cy.get('@logoutErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
})

Given('que o login institucional foi realizado para renovar o token', () => {
	autenticarNaApi()
})

Given('o refresh token foi removido da sessao', () => {
	cy.clearCookies()
})

When('eu envio a requisicao de renovacao do token', () => {
	const configuredApiBaseUrl = Cypress.env('api_base_url')

	if (!configuredApiBaseUrl) {
		throw new Error('Configure API_BASE_URL em tests/.env com a URL do backend.')
	}

	cy.request({
		method: 'POST',
		url: `${configuredApiBaseUrl.replace(/\/$/, '')}/api/v1/auth/token/refresh/`,
		failOnStatusCode: false, log: false,
	}).then(processarResposta((response) => { definirTokenRenovado(response.body?.token); return resumirResposta(response) })).as('refreshResponse')
})

Then('a API deve responder a renovacao com status 200', () => {
	cy.get('@refreshResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true))
})

Then('a resposta da renovacao deve conter um novo token', () => {
	cy.get('@refreshResponse', { log: false }).then(processarResposta(({ body }) => expect(body.tokenInformado, 'Token renovado informado').to.be.true))
})

Then('a API deve responder a renovacao sem refresh token com status 400', () => {
	cy.get('@refreshResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 400, 'Contrato da API: igualdade esperada').to.be.true))
})

Given('que o login institucional foi realizado para verificar o token', () => {
	autenticarNaApi()
})

When('eu envio o token para verificacao', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
			method: 'POST',
			url: `${apiBaseUrl}/api/v1/auth/token/verify/`,
			body: { token },
			failOnStatusCode: false, log: false,
		}).then(resumirResposta).as('verifyResponse')
	 }))
})

When('eu envio um token invalido para verificacao', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.request({
		method: 'POST',
		url: `${apiBaseUrl}/api/v1/auth/token/verify/`,
		body: { token: 'token-invalido' },
		failOnStatusCode: false, log: false,
	}).then(resumirResposta).as('verifyResponse')
})

Then('a API deve responder a verificacao com status 200', () => {
	cy.get('@verifyResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true))
})

Then('a API deve responder a verificacao com status 401', () => {
	cy.get('@verifyResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 401, 'Contrato da API: igualdade esperada').to.be.true))
})

Given('que o login institucional foi realizado', () => {
	autenticarNaApi()
})

When('eu consulto meu perfil autenticado', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
			method: 'GET',
			url: `${apiBaseUrl}/api/v1/auth/me/`,
			headers: {
				Authorization: `Bearer ${token}`,
			},
			failOnStatusCode: false, log: false,
		}).then(processarResposta(({ status, body }) => ({ status, perfilInformado: ehObjeto(body) && !estaVazio(body) }))).as('meResponse')
	 }))
})

Then('a API deve responder ao perfil com status 200', () => {
	cy.get('@meResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true))
})

Then('a resposta do perfil deve conter os dados do usuario', () => {
	cy.get('@meResponse', { log: false }).should(processarResposta(({ perfilInformado }) => expect(perfilInformado, 'Perfil deve ser um objeto nao vazio').to.be.true))
})

When('eu consulto meu perfil sem token', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.request({
		method: 'GET',
		url: `${apiBaseUrl}/api/v1/auth/me/`,
		failOnStatusCode: false, log: false,
	}).then(resumirResposta).as('meErrorResponse')
})

When('eu consulto meu perfil com token invalido', () => {
	const apiBaseUrl = Cypress.env('api_base_url').replace(/\/$/, '')

	cy.request({
		method: 'GET',
		url: `${apiBaseUrl}/api/v1/auth/me/`,
		headers: { Authorization: 'Bearer token-invalido' },
		failOnStatusCode: false, log: false,
	}).then(resumirResposta).as('meErrorResponse')
})

Then('a API deve responder ao perfil com status 401', () => {
	cy.get('@meErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 401, 'Contrato da API: igualdade esperada').to.be.true))
})

exports.autenticarNaApi = autenticarNaApi
exports.validarToken = validarToken

When('envio verificacao sem token no payload', () => cy.request({
  method: 'POST', url: Cypress.env('api_base_url').replace(/\/$/, '') + '/api/v1/auth/token/verify/',
  body: {}, failOnStatusCode: false, log: false,
}).then(resumirResposta).as('verifyResponse'))
Then('a verificacao sem token deve retornar 400', () => cy.get('@verifyResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 400, 'Contrato da API: igualdade esperada').to.be.true)))
When('envio um refresh token invalido', () => {
  cy.clearCookies()
  return cy.request({ method: 'POST', url: Cypress.env('api_base_url').replace(/\/$/, '') + '/api/v1/auth/token/refresh/', body: { refresh: 'token-invalido' }, failOnStatusCode: false, log: false }).then(resumirResposta).as('refreshResponse')
})
Then('o refresh invalido deve retornar 401', () => cy.get('@refreshResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 401, 'Contrato da API: igualdade esperada').to.be.true)))
Then('o token renovado deve permitir consultar meu perfil', () => cy.get('@refreshResponse', { log: false }).then(processarResposta(() => {
  validarToken(obterTokenRenovado())
  return cy.request({ url: Cypress.env('api_base_url').replace(/\/$/, '') + '/api/v1/auth/me/', headers: { Authorization: 'Bearer ' + obterTokenRenovado() }, failOnStatusCode: false, log: false }).then(preservarResposta).then(processarResposta((res) => {
    expect(res.status === 200, 'res.status: igualdade esperada').to.be.true
    expect(ehObjeto(res.body) && !estaVazio(res.body), 'res.body: tipo object; nao vazio').to.be.true
  }))
})))
