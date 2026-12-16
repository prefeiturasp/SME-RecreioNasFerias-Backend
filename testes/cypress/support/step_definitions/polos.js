const { preservarResposta, processarResposta, protegerDados } = require('../utils/dados-operacionais.cjs')
const { obterToken } = require('../utils/sessao.cjs')
const { estaVazio, possuiCampos } = require('../utils/contratos.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { Given, When, Then } = require('@badeball/cypress-cucumber-preprocessor')
const { autenticarNaApi } = require('./autenticacao.cjs')

const obterApiBaseUrl = () => Cypress.env('api_base_url').replace(/\/$/, '')

const obterPoloPayload = (sufixo = String(Date.now()).slice(-6)) => ({
	codigo_eol: sufixo,
	nome_polo: `Polo automatizado ${sufixo}`,
	nome_osc: 'OSC automatizada',
	dre_nome: 'DRE automatizada',
	dre_codigo_eol: `DRE${sufixo}`,
	tipo_ue: 'EMEF',
	quantidade_maxima_alunos: 100,
	tipo: 'oficial',
	gestao: 'direta',
	cep: '01000-000',
	tipo_logradouro: 'Rua',
	logradouro: 'Rua Automatizada',
	bairro: 'Centro',
	numero: '100',
	nome_gestor: 'Gestor automatizado',
	email: 'gestor.automatizado@example.com',
	telefone: '11999999999',
})

const criarPoloExclusivo = (token) => {
	return cy
		.request({
			method: 'POST',
			url: `${obterApiBaseUrl()}/api/v1/polos/`,
			headers: { Authorization: `Bearer ${token}` },
			body: obterPoloPayload(),
			failOnStatusCode: false, log: false,
		}).then(preservarResposta)
		.then(processarResposta((response) => {
			expect(response.status === 201, 'HTTP esperado: 201').to.be.true
			return response.body
		}))
}

const excluirPoloExclusivo = (token, uuid) => {
	return cy.request({
		method: 'DELETE',
		url: `${obterApiBaseUrl()}/api/v1/polos/${uuid}/`,
		headers: { Authorization: `Bearer ${token}` },
		failOnStatusCode: false, log: false,
	}).then(preservarResposta)
}

const autenticarPara = () => {
	autenticarNaApi()
}

const buscarPolo = (alias = 'poloAtual') => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
		log: false,
			method: 'GET',
			url: `${obterApiBaseUrl()}/api/v1/polos/`,
			headers: { Authorization: `Bearer ${token}` },
		}).then(preservarResposta).then(processarResposta((response) => {
			expect(response.status === 200, 'response.status: igualdade esperada').to.be.true
			expect(Array.isArray(response.body.results) && !estaVazio(response.body.results), 'polos da pagina').to.be.true
			cy.wrap(protegerDados(response.body.results[0]), { log: false }).as(alias)
		}))
	 }))
}

Given('que o login institucional foi realizado para consultar polos', () => autenticarPara('consultar polos'))

When('eu consulto a lista de polos', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
			method: 'GET',
			url: `${obterApiBaseUrl()}/api/v1/polos/`,
			headers: { Authorization: `Bearer ${token}` },
			failOnStatusCode: false, log: false,
		}).then(preservarResposta).as('polosResponse')
	 }))
})

When('eu consulto a lista de polos sem token', () => {
	cy.request({
		method: 'GET',
		url: `${obterApiBaseUrl()}/api/v1/polos/`,
		failOnStatusCode: false, log: false,
	}).then(preservarResposta).as('polosErrorResponse')
})

Then('a API deve responder a lista de polos com status 200', () => cy.get('@polosResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true)))
Then('a resposta deve conter uma lista de polos', () => {
	cy.get('@polosResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(possuiCampos(valor, ['count', 'next', 'previous', 'results']), 'Contrato da API: campos obrigatorios do contrato').to.be.true))
	cy.get('@polosResponse', { log: false }).then(processarResposta((resposta) => resposta["body"]["count"])).should(processarResposta((valor) => expect(typeof valor === 'number', 'Contrato da API: tipo number').to.be.true)).should(processarResposta((valor) => expect(valor >= 0, 'Contrato da API: limite minimo').to.be.true))
	cy.get('@polosResponse', { log: false }).then(processarResposta((resposta) => resposta["body"]["results"])).should(processarResposta((valor) => expect(Array.isArray(valor), 'Contrato da API: tipo array').to.be.true))
})
Then('a API deve responder a lista de polos com status 401', () => cy.get('@polosErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 401, 'Contrato da API: igualdade esperada').to.be.true)))

Given('que o login institucional foi realizado para consultar um polo', () => autenticarPara('consultar um polo'))
Given('existe um polo cadastrado', () => buscarPolo('poloUuid'))

When('eu consulto o polo pelo UUID', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken(); return cy.get('@poloUuid', { log: false }).then(processarResposta((polo) => {
			cy.request({
				method: 'GET',
				url: `${obterApiBaseUrl()}/api/v1/polos/${polo.uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('poloResponse')
		})) }))
})

When('eu consulto um polo pelo UUID sem token', () => {
	cy.request({
		method: 'GET',
		url: `${obterApiBaseUrl()}/api/v1/polos/00000000-0000-0000-0000-000000000000/`,
		failOnStatusCode: false, log: false,
	}).then(preservarResposta).as('poloErrorResponse')
})

Then('a API deve responder ao detalhe do polo com status 200', () => cy.get('@poloResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true)))
Then('a resposta deve conter os dados principais do polo', () => cy.get('@poloResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(
  possuiCampos(valor, ['uuid', 'codigo_eol', 'nome_polo', 'nome_osc', 'dre_nome', 'dre_codigo_eol', 'tipo_ue', 'quantidade_maxima_alunos']),
  'Contrato da API: campos obrigatorios do contrato'
).to.be.true)))
Then('a API deve responder ao detalhe do polo com status 401', () => cy.get('@poloErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 401, 'Contrato da API: igualdade esperada').to.be.true)))

Given('que o login institucional foi realizado para criar polo', () => {
	autenticarNaApi()
})

When('eu envio os dados de um novo polo', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
			method: 'POST',
			url: `${obterApiBaseUrl()}/api/v1/polos/`,
			headers: { Authorization: `Bearer ${token}` },
			body: obterPoloPayload(),
			failOnStatusCode: false, log: false,
		}).then(preservarResposta).as('criacaoPoloResponse')
	 }))
})

When('eu envio um payload invalido para criar polo', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
			method: 'POST',
			url: `${obterApiBaseUrl()}/api/v1/polos/`,
			headers: { Authorization: `Bearer ${token}` },
			body: {},
			failOnStatusCode: false, log: false,
		}).then(preservarResposta).as('criacaoPoloErrorResponse')
	 }))
})

Then('a API deve responder a criacao de polo com status 201', () => {
	cy.get('@criacaoPoloResponse', { log: false }).then(processarResposta((response) => {
		expect(response.status === 201, 'HTTP esperado: 201').to.be.true
	}))
})

Then('a resposta deve conter os dados do polo criado', () => {
	cy.get('@criacaoPoloResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(
	  possuiCampos(valor, ['uuid', 'codigo_eol', 'nome_polo', 'nome_osc', 'dre_nome', 'dre_codigo_eol', 'tipo_ue', 'quantidade_maxima_alunos']),
	  'Contrato da API: campos obrigatorios do contrato'
	).to.be.true))
})

Then('a API deve responder a criacao de polo com status 400', () => {
	cy.get('@criacaoPoloErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 400, 'Contrato da API: igualdade esperada').to.be.true))
})

Given('que o login institucional foi realizado para atualizar polo', () => autenticarPara('atualizar polo'))
Given('existe um polo para atualizar', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		criarPoloExclusivo(token).as('poloAtual')
	 }))
})

When('eu atualizo os dados do polo', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken(); return cy.get('@poloAtual', { log: false }).then(processarResposta((polo) => {
			cy.request({
				method: 'PUT',
				url: `${obterApiBaseUrl()}/api/v1/polos/${polo.uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				body: {
					codigo_eol: polo.codigo_eol,
					nome_polo: `${polo.nome_polo} - atualizado`,
					nome_osc: polo.nome_osc,
					dre_nome: polo.dre_nome,
					dre_codigo_eol: polo.dre_codigo_eol,
					tipo_ue: polo.tipo_ue,
					quantidade_maxima_alunos: polo.quantidade_maxima_alunos,
					tipo: polo.tipo,
					gestao: polo.gestao,
				},
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('atualizacaoPoloResponse')
		})) }))
})

When('eu envio um payload invalido para atualizar polo', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken(); return cy.get('@poloAtual', { log: false }).then(processarResposta((polo) => {
			cy.request({
				method: 'PUT',
				url: `${obterApiBaseUrl()}/api/v1/polos/${polo.uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				body: {},
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('atualizacaoPoloErrorResponse')
		})) }))
})

Then('a API deve responder a atualizacao de polo com status 200', () => {
	cy.get('@atualizacaoPoloResponse', { log: false }).then(processarResposta((response) => {
		expect(response.status === 200, 'HTTP esperado: 200').to.be.true
	}))
})
Then('a resposta deve conter os dados atualizados do polo', () => {
	cy.get('@atualizacaoPoloResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(
	  possuiCampos(valor, ['uuid', 'codigo_eol', 'nome_polo', 'nome_osc', 'dre_nome', 'dre_codigo_eol', 'tipo_ue', 'quantidade_maxima_alunos']),
	  'Contrato da API: campos obrigatorios do contrato'
	).to.be.true))
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@poloAtual', { log: false }).then(processarResposta((polo) => {
			excluirPoloExclusivo(token, polo.uuid).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
		}))
	 }))
})
Then('a API deve responder a atualizacao de polo com status 400', () => {
	cy.get('@atualizacaoPoloErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 400, 'Contrato da API: igualdade esperada').to.be.true))
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@poloAtual', { log: false }).then(processarResposta((polo) => {
			excluirPoloExclusivo(token, polo.uuid).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
		}))
	 }))
})

Given('que o login institucional foi realizado para atualizar polo parcialmente', () => autenticarPara('atualizar polo parcialmente'))
Given('existe um polo para atualizar parcialmente', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		criarPoloExclusivo(token).as('poloParcial')
	 }))
})

When('eu atualizo parcialmente os dados do polo', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken(); return cy.get('@poloParcial', { log: false }).then(processarResposta((polo) => {
			cy.request({
				method: 'PATCH',
				url: `${obterApiBaseUrl()}/api/v1/polos/${polo.uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				body: { nome_polo: `${polo.nome_polo} - parcial` },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('atualizacaoPoloParcialResponse')
		})) }))
})

When('eu envio um payload invalido para atualizar polo parcialmente', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken(); return cy.get('@poloParcial', { log: false }).then(processarResposta((polo) => {
			cy.request({
				method: 'PATCH',
				url: `${obterApiBaseUrl()}/api/v1/polos/${polo.uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				body: { nome_polo: '' },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('atualizacaoPoloParcialErrorResponse')
		})) }))
})

Then('a API deve responder a atualizacao parcial de polo com status 200', () => {
	cy.get('@atualizacaoPoloParcialResponse', { log: false }).then(processarResposta((response) => {
		expect(response.status === 200, 'HTTP esperado: 200').to.be.true
	}))
})
Then('a resposta deve conter os dados do polo atualizado parcialmente', () => {
	cy.get('@atualizacaoPoloParcialResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(
	  possuiCampos(valor, ['uuid', 'codigo_eol', 'nome_polo', 'nome_osc', 'dre_nome', 'dre_codigo_eol', 'tipo_ue', 'quantidade_maxima_alunos']),
	  'Contrato da API: campos obrigatorios do contrato'
	).to.be.true))
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@poloParcial', { log: false }).then(processarResposta((polo) => {
			excluirPoloExclusivo(token, polo.uuid).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
		}))
	 }))
})
Then('a API deve responder a atualizacao parcial de polo com status 400', () => {
	cy.get('@atualizacaoPoloParcialErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 400, 'Contrato da API: igualdade esperada').to.be.true))
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@poloParcial', { log: false }).then(processarResposta((polo) => {
			excluirPoloExclusivo(token, polo.uuid).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
		}))
	 }))
})

Given('que o login institucional foi realizado para excluir polo', () => autenticarPara('excluir polo'))

Given('um polo exclusivo foi criado para exclusao', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
			method: 'POST',
			url: `${obterApiBaseUrl()}/api/v1/polos/`,
			headers: { Authorization: `Bearer ${token}` },
			body: obterPoloPayload(),
			failOnStatusCode: false, log: false,
		}).then(preservarResposta).then(processarResposta((response) => {
			expect(response.status === 201, 'HTTP esperado: 201').to.be.true
			cy.wrap(protegerDados(response.body.uuid), { log: false }).as('poloExclusaoUuid')
		}))
	 }))
})

When('eu excluo o polo pelo UUID', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken(); return cy.get('@poloExclusaoUuid', { log: false }).then(processarResposta((uuid) => {
			cy.request({
				method: 'DELETE',
				url: `${obterApiBaseUrl()}/api/v1/polos/${uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('exclusaoPoloResponse')
		})) }))
})

Then('a API deve responder a exclusao de polo com status 204', () => {
	cy.get('@exclusaoPoloResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
	cy.get('@exclusaoPoloResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(estaVazio(valor), 'Contrato da API: vazio').to.be.true))
})

Given('que o login institucional foi realizado para consultar DREs', () => autenticarPara('consultar DREs'))
When('eu consulto a lista de DREs', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken(); return cy
			.request({
				method: 'GET',
				url: `${obterApiBaseUrl()}/api/v1/polos/dres/`,
				headers: { Authorization: `Bearer ${token}` },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta)
			.as('dresResponse') }))
})
When('eu consulto a lista de DREs sem token', () =>
	cy
		.request({
			method: 'GET',
			url: `${obterApiBaseUrl()}/api/v1/polos/dres/`,
			failOnStatusCode: false, log: false,
		}).then(preservarResposta)
		.as('dresErrorResponse'),
)
Then('a API deve responder a lista de DREs com status 200', () => cy.get('@dresResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true)))
Then('a resposta deve conter uma lista de DREs', () => cy.get('@dresResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(Array.isArray(valor), 'Contrato da API: tipo array').to.be.true)))
Then('a API deve responder a lista de DREs com status 401', () => cy.get('@dresErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 401, 'Contrato da API: igualdade esperada').to.be.true)))

Given('que o login institucional foi realizado para consultar tipos de escola', () => autenticarPara('consultar tipos de escola'))
When('eu consulto a lista de tipos de escola', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken(); return cy
			.request({
				method: 'GET',
				url: `${obterApiBaseUrl()}/api/v1/polos/tipos-escola/`,
				headers: { Authorization: `Bearer ${token}` },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta)
			.as('tiposEscolaResponse') }))
})
When('eu consulto a lista de tipos de escola sem token', () =>
	cy
		.request({
			method: 'GET',
			url: `${obterApiBaseUrl()}/api/v1/polos/tipos-escola/`,
			failOnStatusCode: false, log: false,
		}).then(preservarResposta)
		.as('tiposEscolaErrorResponse'),
)
Then('a API deve responder a lista de tipos de escola com status 200', () => cy.get('@tiposEscolaResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true)))
Then('a resposta deve conter uma lista de tipos de escola', () => cy.get('@tiposEscolaResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(Array.isArray(valor), 'Contrato da API: tipo array').to.be.true)))
Then('a API deve responder a lista de tipos de escola com status 401', () => cy.get('@tiposEscolaErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 401, 'Contrato da API: igualdade esperada').to.be.true)))


