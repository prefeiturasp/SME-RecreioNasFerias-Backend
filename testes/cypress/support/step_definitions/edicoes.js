const { preservarResposta, processarResposta, protegerDados } = require('../utils/dados-operacionais.cjs')
const { obterToken } = require('../utils/sessao.cjs')
const { ehObjeto, estaVazio, possuiCampos } = require('../utils/contratos.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { Given, When, Then, Before, After } = require('@badeball/cypress-cucumber-preprocessor')
const { autenticarNaApi } = require('./autenticacao.cjs')

let edicoesCriadasNoCadastro = []
Before({ tags: '@edicoes' }, () => { edicoesCriadasNoCadastro = [] })
After({ tags: '@edicoes' }, () => cy.wrap(protegerDados(edicoesCriadasNoCadastro), { log: false }).each(processarResposta((uuid) =>
	excluirEdicaoExclusiva(obterToken(), uuid).then(processarResposta((res) => expect([204, 404].includes(res.status), 'Limpeza da edicao cadastrada').to.be.true)))
))

const obterApiBaseUrl = () => Cypress.env('api_base_url').replace(/\/$/, '')

const criarEdicaoExclusiva = (token, finalidade) => {
	return cy
		.request({ log: false,
			method: 'GET',
			url: `${obterApiBaseUrl()}/api/v1/edicoes/`,
			headers: { Authorization: `Bearer ${token}` },
		}).then(preservarResposta)
		.then(processarResposta((response) => {
			const maiorDataFim = response.body.reduce((maiorData, edicao) => {
				return edicao.data_fim > maiorData ? edicao.data_fim : maiorData
			}, '2030-01-01')
			const dataInicio = new Date(`${maiorDataFim}T00:00:00Z`)
			dataInicio.setUTCDate(dataInicio.getUTCDate() + 1)
			const dataFim = new Date(dataInicio)
			dataFim.setUTCDate(dataFim.getUTCDate() + 7)
			const formatarData = (data) => data.toISOString().slice(0, 10)

			return cy
				.request({ log: false,
					method: 'POST',
					url: `${obterApiBaseUrl()}/api/v1/edicoes/`,
					headers: { Authorization: `Bearer ${token}` },
					body: {
						nome: `Edicao para ${finalidade} ${Date.now()}`,
						data_inicio: formatarData(dataInicio),
						data_fim: formatarData(dataFim),
						inscricoes_inicio: formatarData(dataInicio),
						inscricoes_fim: formatarData(dataInicio),
					},
				}).then(preservarResposta)
				.then(processarResposta((criacaoResponse) => {
					expect(criacaoResponse.status === 201, 'HTTP esperado: 201').to.be.true
					return criacaoResponse.body
				}))
		}))
}

const excluirEdicaoExclusiva = (token, uuid) => {
	return cy.request({
		method: 'DELETE',
		url: `${obterApiBaseUrl()}/api/v1/edicoes/${uuid}/`,
		headers: { Authorization: `Bearer ${token}` },
		failOnStatusCode: false, log: false,
	}).then(preservarResposta)
}

Given('que o login institucional foi realizado para consultar edicoes', () => {
	autenticarNaApi()
})

When('eu consulto a lista de edicoes', () => {
	const apiBaseUrl = obterApiBaseUrl()

	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
			method: 'GET',
			url: `${apiBaseUrl}/api/v1/edicoes/`,
			headers: { Authorization: `Bearer ${token}` },
			failOnStatusCode: false, log: false,
		}).then(preservarResposta).as('edicoesResponse')
	 }))
})

When('eu consulto a lista de edicoes sem token', () => {
	const apiBaseUrl = obterApiBaseUrl()

	cy.request({
		method: 'GET',
		url: `${apiBaseUrl}/api/v1/edicoes/`,
		failOnStatusCode: false, log: false,
	}).then(preservarResposta).as('edicoesErrorResponse')
})

Then('a API deve responder a lista de edicoes com status 200', () => {
	cy.get('@edicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true))
})

Then('a resposta deve conter uma lista de edicoes', () => {
	cy.get('@edicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(Array.isArray(valor), 'Contrato da API: tipo array').to.be.true))
})

Then('cada edicao deve possuir os campos principais', () => {
	cy.get('@edicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"]))
		.then(processarResposta((edicoes) => {
			const camposObrigatorios = ['uuid', 'nome', 'data_inicio', 'data_fim', 'inscricoes_inicio', 'inscricoes_fim', 'quantidade_inscritos', 'quantidade_atendimento_efetivo', 'quantidade_passeios', 'quantidade_apresentacoes', 'status', 'status_label', 'ativo', 'criado_em', 'atualizado_em']
			edicoes.forEach((edicao, indice) => {
				expect(ehObjeto(edicao), `Edicao no indice ${indice}`).to.be.true
				const camposAusentes = camposObrigatorios.filter((campo) => !Object.prototype.hasOwnProperty.call(edicao, campo))
				expect(estaVazio(camposAusentes), `Edicao no indice ${indice}: campos obrigatorios ausentes`).to.be.true
			})
		}))
})

Then('a API deve responder a lista de edicoes com status 401', () => {
	cy.get('@edicoesErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 401, 'Contrato da API: igualdade esperada').to.be.true))
})

Given('que o login institucional foi realizado para consultar uma edicao', () => {
	autenticarNaApi()
})

Given('existe uma edicao cadastrada', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
		log: false,
			method: 'GET',
			url: `${obterApiBaseUrl()}/api/v1/edicoes/`,
			headers: { Authorization: `Bearer ${token}` },
		}).then(preservarResposta).then(processarResposta((response) => {
			expect(Array.isArray(response.body) && !estaVazio(response.body), 'response.body: tipo array; nao vazio').to.be.true
			cy.wrap(protegerDados(response.body[0].uuid), { log: false }).as('edicaoUuid')
		}))
	 }))
})

When('eu consulto a edicao pelo UUID', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoUuid', { log: false }).then(processarResposta((uuid) => {
			cy.request({
				method: 'GET',
				url: `${obterApiBaseUrl()}/api/v1/edicoes/${uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('edicaoResponse')
		}))
	 }))
})

When('eu consulto uma edicao pelo UUID sem token', () => {
	cy.request({
		method: 'GET',
		url: `${obterApiBaseUrl()}/api/v1/edicoes/00000000-0000-0000-0000-000000000000/`,
		failOnStatusCode: false, log: false,
	}).then(preservarResposta).as('edicaoErrorResponse')
})

Then('a API deve responder ao detalhe da edicao com status 200', () => {
	cy.get('@edicaoResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 200, 'Contrato da API: igualdade esperada').to.be.true))
})

Then('a resposta deve conter os dados principais da edicao', () => {
	cy.get('@edicaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(
	  possuiCampos(valor, ['uuid', 'nome', 'data_inicio', 'data_fim', 'inscricoes_inicio', 'inscricoes_fim', 'status', 'status_label', 'ativo']),
	  'Contrato da API: campos obrigatorios do contrato'
	).to.be.true))
})

Then('a API deve responder ao detalhe da edicao com status 401', () => {
	cy.get('@edicaoErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 401, 'Contrato da API: igualdade esperada').to.be.true))
})

Given('que o login institucional foi realizado para criar edicao', () => {
	autenticarNaApi()
})

When('eu envio os dados de uma nova edicao', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
		log: false,
			method: 'GET',
			url: `${obterApiBaseUrl()}/api/v1/edicoes/`,
			headers: { Authorization: `Bearer ${token}` },
		}).then(preservarResposta).then(processarResposta((response) => {
			const datasConfiguradas = [Cypress.env('edicao_data_inicio'), Cypress.env('edicao_data_fim'), Cypress.env('edicao_inscricoes_inicio'), Cypress.env('edicao_inscricoes_fim')]
			const maiorDataFim = response.body.reduce((maiorData, edicao) => {
				return [maiorData, edicao.data_fim, edicao.inscricoes_fim].sort().pop()
			}, '2030-01-01')
			const dataBase = new Date(`${maiorDataFim}T00:00:00Z`)

			dataBase.setUTCDate(dataBase.getUTCDate() + 15)
			const dataInicio = datasConfiguradas[0] || dataBase.toISOString().slice(0, 10)
			const dataFim =
				datasConfiguradas[1] ||
				(() => {
					const data = new Date(`${dataInicio}T00:00:00Z`)
					data.setUTCDate(data.getUTCDate() + 30)
					return data.toISOString().slice(0, 10)
				})()
			const inscricoesInicio =
				datasConfiguradas[2] ||
				(() => {
					const data = new Date(`${dataInicio}T00:00:00Z`)
					data.setUTCDate(data.getUTCDate() - 14)
					return data.toISOString().slice(0, 10)
				})()
			const inscricoesFim =
				datasConfiguradas[3] ||
				(() => {
					const data = new Date(`${dataInicio}T00:00:00Z`)
					data.setUTCDate(data.getUTCDate() - 1)
					return data.toISOString().slice(0, 10)
				})()
			const payload = {
				nome: `Edicao automatizada ${Date.now()}`,
				data_inicio: dataInicio,
				data_fim: dataFim,
				inscricoes_inicio: inscricoesInicio,
				inscricoes_fim: inscricoesFim,
			}

			cy.request({
				method: 'POST',
				url: `${obterApiBaseUrl()}/api/v1/edicoes/`,
				headers: { Authorization: `Bearer ${token}` },
				body: payload,
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).then(processarResposta((res) => {
				if (res.status === 201 && res.body.uuid) edicoesCriadasNoCadastro.push(res.body.uuid)
				return res
			})).as('criacaoEdicaoResponse')
		}))
	 }))
})

When('eu envio um payload invalido para criar edicao', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
			method: 'POST',
			url: `${obterApiBaseUrl()}/api/v1/edicoes/`,
			headers: { Authorization: `Bearer ${token}` },
			body: {},
			failOnStatusCode: false, log: false,
		}).then(preservarResposta).as('criacaoEdicaoErrorResponse')
	 }))
})

Then('a API deve responder a criacao de edicao com status 201', () => {
	cy.get('@criacaoEdicaoResponse', { log: false }).then(processarResposta((response) => {
		expect(response.status === 201, 'HTTP esperado: 201').to.be.true
	}))
})

Then('a resposta deve conter os dados da edicao criada', () => {
	cy.get('@criacaoEdicaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(
	  possuiCampos(valor, ['uuid', 'nome', 'data_inicio', 'data_fim', 'inscricoes_inicio', 'inscricoes_fim', 'status', 'status_label', 'ativo']),
	  'Contrato da API: campos obrigatorios do contrato'
	).to.be.true))
})

Then('a API deve responder a criacao de edicao com status 400', () => {
	cy.get('@criacaoEdicaoErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 400, 'Contrato da API: igualdade esperada').to.be.true))
})

Given('que o login institucional foi realizado para atualizar edicao', () => {
	autenticarNaApi()
})

Given('existe uma edicao para atualizar', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		criarEdicaoExclusiva(token, 'atualizacao completa').as('edicaoAtual')
	 }))
})

When('eu atualizo os dados da edicao', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoAtual', { log: false }).then(processarResposta((edicao) => {
			cy.request({
				method: 'PUT',
				url: `${obterApiBaseUrl()}/api/v1/edicoes/${edicao.uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				body: {
					nome: `${edicao.nome} - atualizado ${Date.now()}`,
					data_inicio: edicao.data_inicio,
					data_fim: edicao.data_fim,
					inscricoes_inicio: edicao.inscricoes_inicio,
					inscricoes_fim: edicao.inscricoes_fim,
				},
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('atualizacaoEdicaoResponse')
		}))
	 }))
})

When('eu envio um payload invalido para atualizar edicao', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoAtual', { log: false }).then(processarResposta((edicao) => {
			cy.request({
				method: 'PUT',
				url: `${obterApiBaseUrl()}/api/v1/edicoes/${edicao.uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				body: {},
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('atualizacaoEdicaoErrorResponse')
		}))
	 }))
})

Then('a API deve responder a atualizacao de edicao com status 200', () => {
	cy.get('@atualizacaoEdicaoResponse', { log: false }).then(processarResposta((response) => {
		expect(response.status === 200, 'HTTP esperado: 200').to.be.true
	}))
})

Then('a resposta deve conter os dados atualizados da edicao', () => {
	cy.get('@atualizacaoEdicaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(
	  possuiCampos(valor, ['uuid', 'nome', 'data_inicio', 'data_fim', 'inscricoes_inicio', 'inscricoes_fim', 'status', 'status_label', 'ativo']),
	  'Contrato da API: campos obrigatorios do contrato'
	).to.be.true))
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoAtual', { log: false }).then(processarResposta((edicao) => {
			excluirEdicaoExclusiva(token, edicao.uuid).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
		}))
	 }))
})

Then('a API deve responder a atualizacao de edicao com status 400', () => {
	cy.get('@atualizacaoEdicaoErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 400, 'Contrato da API: igualdade esperada').to.be.true))
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoAtual', { log: false }).then(processarResposta((edicao) => {
			excluirEdicaoExclusiva(token, edicao.uuid).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
		}))
	 }))
})

Given('que o login institucional foi realizado para atualizar edicao parcialmente', () => {
	autenticarNaApi()
})

Given('existe uma edicao para atualizar parcialmente', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		criarEdicaoExclusiva(token, 'atualizacao parcial').as('edicaoParcial')
	 }))
})

When('eu atualizo parcialmente os dados da edicao', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoParcial', { log: false }).then(processarResposta((edicao) => {
			cy.request({
				method: 'PATCH',
				url: `${obterApiBaseUrl()}/api/v1/edicoes/${edicao.uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				body: { nome: `${edicao.nome} - parcial ${Date.now()}` },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('atualizacaoParcialResponse')
		}))
	 }))
})

When('eu envio um payload invalido para atualizar edicao parcialmente', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoParcial', { log: false }).then(processarResposta((edicao) => {
			cy.request({
				method: 'PATCH',
				url: `${obterApiBaseUrl()}/api/v1/edicoes/${edicao.uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				body: { nome: '' },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('atualizacaoParcialErrorResponse')
		}))
	 }))
})

Then('a API deve responder a atualizacao parcial com status 200', () => {
	cy.get('@atualizacaoParcialResponse', { log: false }).then(processarResposta((response) => {
		expect(response.status === 200, 'HTTP esperado: 200').to.be.true
	}))
})

Then('a resposta deve conter os dados da edicao atualizada parcialmente', () => {
	cy.get('@atualizacaoParcialResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(
	  possuiCampos(valor, ['uuid', 'nome', 'data_inicio', 'data_fim', 'inscricoes_inicio', 'inscricoes_fim', 'status', 'status_label', 'ativo']),
	  'Contrato da API: campos obrigatorios do contrato'
	).to.be.true))
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoParcial', { log: false }).then(processarResposta((edicao) => {
			excluirEdicaoExclusiva(token, edicao.uuid).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
		}))
	 }))
})

Then('a API deve responder a atualizacao parcial com status 400', () => {
	cy.get('@atualizacaoParcialErrorResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 400, 'Contrato da API: igualdade esperada').to.be.true))
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoParcial', { log: false }).then(processarResposta((edicao) => {
			excluirEdicaoExclusiva(token, edicao.uuid).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
		}))
	 }))
})

Given('que o login institucional foi realizado para excluir edicao', () => {
	autenticarNaApi()
})

Given('uma edicao exclusiva foi criada para exclusao', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.request({
		log: false,
			method: 'GET',
			url: `${obterApiBaseUrl()}/api/v1/edicoes/`,
			headers: { Authorization: `Bearer ${token}` },
		}).then(preservarResposta).then(processarResposta((response) => {
			const maiorDataFim = response.body.reduce((maiorData, edicao) => {
				return edicao.data_fim > maiorData ? edicao.data_fim : maiorData
			}, '2030-01-01')
			const dataInicio = new Date(`${maiorDataFim}T00:00:00Z`)
			dataInicio.setUTCDate(dataInicio.getUTCDate() + 1)
			const dataFim = new Date(dataInicio)
			dataFim.setUTCDate(dataFim.getUTCDate() + 7)
			const formatarData = (data) => data.toISOString().slice(0, 10)
			const payload = {
				nome: `Edicao para exclusao ${Date.now()}`,
				data_inicio: formatarData(dataInicio),
				data_fim: formatarData(dataFim),
				inscricoes_inicio: formatarData(dataInicio),
				inscricoes_fim: formatarData(dataInicio),
			}

			cy.request({
		log: false,
				method: 'POST',
				url: `${obterApiBaseUrl()}/api/v1/edicoes/`,
				headers: { Authorization: `Bearer ${token}` },
				body: payload,
			}).then(preservarResposta).then(processarResposta((resposta) => resposta["body"]["uuid"]))
				.as('edicaoExclusaoUuid')
		}))
	 }))
})

When('eu excluo a edicao pelo UUID', () => {
	cy.then({ log: false }, processarResposta(() => { const token = obterToken();
		cy.get('@edicaoExclusaoUuid', { log: false }).then(processarResposta((uuid) => {
			cy.request({
				method: 'DELETE',
				url: `${obterApiBaseUrl()}/api/v1/edicoes/${uuid}/`,
				headers: { Authorization: `Bearer ${token}` },
				failOnStatusCode: false, log: false,
			}).then(preservarResposta).as('exclusaoEdicaoResponse')
		}))
	 }))
})

Then('a API deve responder a exclusao de edicao com status 204', () => {
	cy.get('@exclusaoEdicaoResponse', { log: false }).then(processarResposta((resposta) => resposta["status"])).should(processarResposta((valor) => expect(valor === 204, 'Contrato da API: igualdade esperada').to.be.true))
	cy.get('@exclusaoEdicaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(estaVazio(valor), 'Contrato da API: vazio').to.be.true))
})


