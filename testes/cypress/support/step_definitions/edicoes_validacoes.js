const { preservarResposta, processarResposta, protegerDados } = require('../utils/dados-operacionais.cjs')
const { obterToken } = require('../utils/sessao.cjs')
const { estaVazio, incluiValores } = require('../utils/contratos.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { Given, When, Then, Before, After } = require('@badeball/cypress-cucumber-preprocessor')
const { autenticarNaApi } = require('./autenticacao.cjs')

const raiz = '/api/v1/edicoes/'
const inexistente = '00000000-0000-0000-0000-000000000000'
const camposEditaveis = ['nome', 'data_inicio', 'data_fim', 'inscricoes_inicio', 'inscricoes_fim']
const editar = (edicao) => Object.fromEntries(camposEditaveis.map((campo) => [campo, edicao[campo]]))
const dia = (data, deslocamento) => new Date(Date.parse(`${data}T00:00:00Z`) + deslocamento * 86400000).toISOString().slice(0, 10)

let estado

Before({ tags: '@edicoes_validacoes' }, () => {
	estado = { criadas: [], edicoes: [], payloads: [], respostas: [] }
})

const requisitar = (method, uuid = '', body, token = estado.token) => cy.request({
	method, url: `${Cypress.env('api_base_url').replace(/\/$/, '')}${raiz}${uuid ? `${uuid}/` : ''}`,
	failOnStatusCode: false, log: false,
	...(token ? { headers: { Authorization: `Bearer ${token}` } } : {}),
	...(body === undefined ? {} : { body }),
}).then(preservarResposta)
const status = (res, esperado) => expect(res.status === esperado, `HTTP esperado: ${esperado}`).to.be.true
const autenticar = () => autenticarNaApi().then(processarResposta(() => { estado.token = obterToken() }))
const registrar = (res) => {
	if (res.status === 201 && res.body.uuid) estado.criadas.push(res.body.uuid)
	return res
}

After({ tags: '@edicoes_validacoes' }, () => {
	const falhas = []
	return cy.wrap(protegerDados([...estado.criadas].reverse()), { log: false }).each(processarResposta((uuid) => requisitar('DELETE', uuid).then(processarResposta((res) => {
		if (![204, 404].includes(res.status)) falhas.push(`${uuid}: HTTP ${res.status}`)
	})))).then(processarResposta(() => expect(estaVazio(falhas), 'Limpeza das edicoes criadas pelo cenario').to.be.true))
})

Given('que autentiquei para validar as regras de edicoes', autenticar)
Given('que existem duas edicoes exclusivas para validar regras', () => autenticar().then(processarResposta(() => requisitar('GET'))).then(processarResposta((res) => {
	status(res, 200)
	expect(Array.isArray(res.body), 'res.body: tipo array').to.be.true
	const hoje = new Date().toISOString().slice(0, 10)
	const maiorFim = res.body.reduce((maior, edicao) => [maior, edicao.data_fim, edicao.inscricoes_fim].sort().pop(), dia(hoje, 30))
	return cy.wrap(protegerDados([0, 1]), { log: false }).each(processarResposta((indice) => {
		const deslocamento = 1 + indice * 20
		const body = {
			nome: `Validacao de edicoes ${Date.now()}-${Cypress._.random(100000, 999999)}-${indice}`,
			inscricoes_inicio: dia(maiorFim, deslocamento), inscricoes_fim: dia(maiorFim, deslocamento + 2),
			data_inicio: dia(maiorFim, deslocamento + 3), data_fim: dia(maiorFim, deslocamento + 10),
		}
		estado.payloads.push(body)
		return requisitar('POST', '', body).then(processarResposta(registrar)).then(processarResposta((response) => {
			status(response, 201)
			expect(typeof response.body.uuid === 'string' && !estaVazio(response.body.uuid), 'response.body.uuid: tipo string; nao vazio').to.be.true
			estado.edicoes.push(response.body)
		}))
	}))
})))

When('acesso edicoes com {string} em {string} com token {string}', (metodo, rota, token) => {
	cy.clearCookies()
	return requisitar(metodo, rota === 'lista' ? '' : inexistente,
		['POST', 'PUT', 'PATCH'].includes(metodo) ? {} : undefined,
		token === 'invalido' ? 'token-invalido' : null).as('validacaoEdicoesResponse')
})
When('acesso uma edicao inexistente com {string}', (metodo) => requisitar(metodo, inexistente,
	['PUT', 'PATCH'].includes(metodo) ? {} : undefined).as('validacaoEdicoesResponse'))
Then('a validacao de edicoes deve responder com status {int}', (esperado) => cy.get('@validacaoEdicoesResponse', { log: false }).then(processarResposta((res) => status(res, esperado))))

const violacao = (regra, base, outra) => {
	switch (regra) {
		case 'nome duplicado': return { nome: outra.nome }
		case 'nome duplicado em maiusculas': return { nome: outra.nome.toUpperCase() }
		case 'nome acima de 255 caracteres': return { nome: 'X'.repeat(256) }
		case 'data invalida': return { data_inicio: '2030-02-30' }
		case 'fim anterior ao inicio': return { data_fim: dia(base.data_inicio, -1) }
		case 'inscricoes invertidas': return { inscricoes_fim: dia(base.inscricoes_inicio, -1) }
		case 'inscricoes apos fim da edicao': return { inscricoes_fim: dia(base.data_fim, 1) }
		case 'sobreposicao de edicoes': return { data_inicio: outra.data_inicio, data_fim: outra.data_fim }
		case 'sobreposicao de inscricoes': return { inscricoes_inicio: outra.inscricoes_inicio, inscricoes_fim: outra.inscricoes_fim }
		default: throw new Error(`Regra desconhecida: ${regra}`)
	}
}

When('envio edicoes com a violacao {string} por POST PUT e PATCH', (regra) => {


	const base = editar(estado.edicoes[1])
	const outra = estado.edicoes[0]
	return cy.wrap(protegerDados(['POST', 'PUT', 'PATCH']), { log: false }).each(processarResposta((metodo) => {
		const candidato = metodo === 'POST' ? {
			nome: `Nova validacao ${Date.now()}-${Cypress._.random(100000, 999999)}`,
			inscricoes_inicio: dia(base.data_fim, 1), inscricoes_fim: dia(base.data_fim, 3),
			data_inicio: dia(base.data_fim, 4), data_fim: dia(base.data_fim, 10),
		} : base
		let alteracoes = violacao(regra, candidato, outra)
		if (regra === 'sobreposicao de edicoes') {

			alteracoes = { ...alteracoes, inscricoes_inicio: candidato.inscricoes_inicio, inscricoes_fim: candidato.inscricoes_fim,
				data_inicio: outra.data_inicio, data_fim: candidato.data_fim }
		}
		const body = metodo === 'PATCH' ? alteracoes : { ...candidato, ...alteracoes }
		return requisitar(metodo, metodo === 'POST' ? '' : estado.edicoes[1].uuid, body).then(processarResposta(registrar)).then(processarResposta((res) => {
			estado.respostas.push({ metodo, response: res })
		}))
	}))
})
Then('as tres operacoes devem retornar 400 sem alterar as edicoes', () => {
	for (const { metodo, response } of estado.respostas) {
		expect(response.status === 400, `${metodo}: status HTTP`).to.be.true
		expect(!estaVazio(response.body), `${metodo}: mensagem de validacao`).to.be.true
	}
	return cy.wrap(protegerDados(estado.edicoes), { log: false }).each(processarResposta((edicao) => requisitar('GET', edicao.uuid).then(processarResposta((res) => {
		status(res, 200)
		expect(Cypress._.isEqual(editar(res.body), editar(edicao)), 'resposta: igualdade esperada').to.be.true
	}))))
})

Then('a primeira edicao deve estar persistida conforme enviada', () => requisitar('GET', estado.edicoes[0].uuid).then(processarResposta((res) => {
	status(res, 200)
	expect(incluiValores(res.body, estado.payloads[0]), 'res.body: campos esperados preservados').to.be.true
	expect(res.body.status === 'planejada', 'res.body.status: igualdade esperada').to.be.true
	expect(res.body.status_label === 'Planejada', 'res.body.status_label: igualdade esperada').to.be.true
})))
When('altero a primeira edicao por PUT e PATCH', () => {
	estado.put = { ...estado.payloads[0], nome: `${estado.payloads[0].nome} PUT`, data_fim: dia(estado.payloads[0].data_fim, 1) }
	return requisitar('PUT', estado.edicoes[0].uuid, estado.put).then(processarResposta((res) => {
		status(res, 200)
		expect(incluiValores(res.body, estado.put), 'res.body: campos esperados preservados').to.be.true
		return requisitar('GET', estado.edicoes[0].uuid)
	})).then(processarResposta((res) => {
		status(res, 200)
		expect(incluiValores(res.body, estado.put), 'res.body: campos esperados preservados').to.be.true
		estado.antesPatch = res.body
		estado.nomePatch = `${estado.payloads[0].nome} PATCH`
		return requisitar('PATCH', estado.edicoes[0].uuid, { nome: estado.nomePatch })
	})).then(processarResposta((res) => {
		status(res, 200)
		expect(res.body.nome === estado.nomePatch, 'res.body.nome: igualdade esperada').to.be.true
	}))
})
Then('os valores devem persistir e o PATCH deve preservar os demais campos', () => requisitar('GET', estado.edicoes[0].uuid).then(processarResposta((res) => {
	status(res, 200)
	expect(res.body.nome === estado.nomePatch, 'res.body.nome: igualdade esperada').to.be.true
	for (const [campo, valor] of Object.entries(estado.antesPatch)) {
		if (!['nome', 'atualizado_em'].includes(campo)) expect(Cypress._.isEqual(res.body[campo], valor), campo).to.be.true
	}
})))
When('excluo a primeira edicao exclusiva de validacao', () => requisitar('DELETE', estado.edicoes[0].uuid).as('validacaoEdicoesResponse'))
Then('consultar a edicao excluida deve retornar 404', () => {
	cy.get('@validacaoEdicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(estaVazio(valor), 'Contrato da API: vazio').to.be.true))
	return requisitar('GET', estado.edicoes[0].uuid).then(processarResposta((res) => status(res, 404)))
})

When('atualizo a edicao no limite {string}', (limite) => {
  const base = estado.edicoes[0]
  const alteracoes = {
    'nome com 255 caracteres': { nome: ('Limite-' + base.uuid + '-').padEnd(255, 'X') },
    'edicao de um dia': { data_fim: base.data_inicio },
    'inscricoes de um dia': { inscricoes_fim: base.inscricoes_inicio },
  }
  estado.limite = alteracoes[limite]
  return requisitar('PATCH', base.uuid, estado.limite).as('validacaoEdicoesResponse')
})
Then('os valores de limite da edicao devem estar persistidos', () => requisitar('GET', estado.edicoes[0].uuid).then(processarResposta((res) => {
  status(res, 200)
  expect(incluiValores(res.body, estado.limite), 'res.body: campos esperados preservados').to.be.true
})))
When('acesso edicao com UUID malformado por {string}', (metodo) => requisitar(metodo, 'uuid-invalido', ['PUT', 'PATCH'].includes(metodo) ? {} : undefined).as('validacaoEdicoesResponse'))
When('acesso a lista de edicoes com metodo nao permitido {string}', (metodo) => requisitar(metodo, '', ['PUT', 'PATCH'].includes(metodo) ? {} : undefined).as('validacaoEdicoesResponse'))
