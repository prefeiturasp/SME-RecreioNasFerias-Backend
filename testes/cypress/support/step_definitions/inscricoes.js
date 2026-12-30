const { preservarResposta, processarResposta, protegerDados } = require('../utils/dados-operacionais.cjs')
const { obterToken } = require('../utils/sessao.cjs')
const { possuiCampos, estaVazio, incluiValores, ehObjeto } = require('../utils/contratos.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { Given, When, Then, Before, After } = require('@badeball/cypress-cucumber-preprocessor')
const { autenticarNaApi } = require('./autenticacao.cjs')
const campos = require('../../fixtures/inscricoes_campos.json')
const inexistente = '00000000-0000-0000-0000-000000000000'
let estado
Before({ tags: '@inscricoes' }, () => { estado = { criadas: [], respostas: [] } })

const request = (method, path = '', options = {}, token = estado.token) => cy.request({
	method, url: `${Cypress.env('api_base_url').replace(/\/$/, '')}/api/v1/inscricoes/${path}`,
	failOnStatusCode: false, log: false,
	...(token ? { headers: { Authorization: `Bearer ${token}` } } : {}), ...options,
}).then(preservarResposta)
const status = (res, esperado) => expect(res.status === esperado, `HTTP esperado ${esperado}, recebido ${res.status}`).to.be.true
const contrato = (body, nome) => expect(possuiCampos(body, campos[nome]), 'body: campos obrigatorios do contrato').to.be.true
const autenticar = () => autenticarNaApi().then(processarResposta(() => { estado.token = obterToken() }))
const registrar = (res) => {
	if (res.status === 201 && res.body.uuid) estado.criadas.push(res.body.uuid)
	return res
}
const rota = (nome, uuid = inexistente) => nome === 'lista' ? '' : nome === 'detalhe' ? `${uuid}/` : ['cancelar', 'reativar', 'historico'].includes(nome) ? `${uuid}/${nome}/` : `${nome}/`
const resposta = (chain) => chain.as('inscricaoResponse')
After({ tags: '@inscricoes' }, () => {
	const falhas = []
	return cy.wrap(protegerDados([...estado.criadas].reverse()), { log: false }).each(processarResposta((uuid) => request('DELETE', `${uuid}/`).then(processarResposta((res) => {
		const ausente = res.status === 400 && res.body?.detalhe === 'Inscrição não encontrada.'
		if (![204, 404].includes(res.status) && !ausente) falhas.push(`${uuid}: HTTP ${res.status}`)
	})))).then(processarResposta(() => expect(estaVazio(falhas), 'Limpeza de inscricoes exclusivas').to.be.true))
})
Given('que autentiquei para gerenciar inscricoes', autenticar)
Given('que criei uma inscricao exclusiva em rascunho', () => autenticar().then(processarResposta(() => {
	estado.payload = { nome_participante: `Participante teste ${Date.now()}-${Cypress._.random(100000, 999999)}`, responsavel_nome: 'Responsavel ficticio', email: 'teste@example.com', aceitou_termo_lgpd: true }
	return request('POST', '', { body: estado.payload }).then(processarResposta(registrar))
})).then(processarResposta((res) => {
	status(res, 201)
	contrato(res.body, 'InscricaoCadastro')
	expect(typeof res.body.uuid === 'string' && !estaVazio(res.body.uuid), 'res.body.uuid: tipo string; nao vazio').to.be.true
	expect(incluiValores(res.body, estado.payload), 'res.body: campos esperados preservados').to.be.true
	expect(res.body.status === 'RASCUNHO', 'res.body.status: igualdade esperada').to.be.true
	estado.uuid = res.body.uuid
	return request('GET', `${estado.uuid}/`)
})).then(processarResposta((res) => {
	status(res, 200)
	contrato(res.body, 'InscricaoDetalhe')
	estado.original = res.body
})))
Then('a inscricao deve estar persistida em rascunho', () => {
	expect(incluiValores(estado.original, { ...estado.payload, uuid: estado.uuid, status: 'RASCUNHO' }), 'estado.original: campos esperados preservados').to.be.true
})

const resumirHistorico = (res) => {
	status(res, 200)
	const { body } = res
	expect(possuiCampos(body, ['count', 'next', 'previous', 'results']), 'Historico: contrato paginado').to.be.true
	expect(Number.isInteger(body.count) && body.count >= 0, 'Historico: quantidade nao negativa').to.be.true
	expect(Array.isArray(body.results), 'Historico: registros devem ser uma lista').to.be.true
	expect(body.count >= body.results.length, 'Historico: quantidade total consistente').to.be.true
	for (const campo of ['next', 'previous']) expect(body[campo] === null || typeof body[campo] === 'string', `Historico: ${campo} nulo ou string`).to.be.true
	body.results.forEach((item, indice) => {
		const rotulo = `Historico ${indice}`
		contrato(item, 'InscricaoHistorico')
		expect(Number.isInteger(item.id), `${rotulo}: identificador inteiro`).to.be.true
		expect(item.inscricao_uuid === estado.uuid, `${rotulo}: pertence a inscricao exclusiva`).to.be.true
		for (const campo of ['tipo_operacao', 'tipo_operacao_label', 'data', 'hora', 'timestamp']) expect(typeof item[campo] === 'string' && item[campo].length > 0, `${rotulo}: ${campo} preenchido`).to.be.true
		expect(!Number.isNaN(Date.parse(item.timestamp)), `${rotulo}: timestamp valido`).to.be.true
		for (const campo of ['operacao_uuid', 'usuario_nome', 'usuario_identificador', 'usuario_identificador_tipo']) expect(item[campo] === null || typeof item[campo] === 'string', `${rotulo}: ${campo} nulo ou string`).to.be.true
		expect(Array.isArray(item.perfis) && item.perfis.every((perfil) => typeof perfil === 'string'), `${rotulo}: perfis em formato valido`).to.be.true
		expect(Array.isArray(item.alteracoes), `${rotulo}: alteracoes devem ser uma lista`).to.be.true
		item.alteracoes.forEach((alteracao, posicao) => {
			contrato(alteracao, 'CampoAlterado')
			expect(typeof alteracao.campo === 'string' && typeof alteracao.campo_label === 'string', `${rotulo}: campo alterado ${posicao} identificado`).to.be.true
		})
	})
	return { status: res.status, body: {
		count: body.count, proximaPagina: body.next !== null, paginaAnterior: body.previous !== null,
		ids: body.results.map((item) => item.id),
		incluiu: body.results.some((item) => item.tipo_operacao === 'INCLUSAO'),
		excluiu: body.results.some((item) => item.tipo_operacao === 'EXCLUSAO'),
		alterouNome: body.results.some((item) => item.tipo_operacao === 'ALTERACAO' && item.alteracoes.some((alteracao) => alteracao.campo === 'nome_participante' && alteracao.de === estado.payload.nome_participante && alteracao.para === estado.nomeAtualizado)),
	} }
}
When('consulto o historico da inscricao exclusiva', () => resposta(request('GET', rota('historico', estado.uuid)).then(processarResposta(resumirHistorico))))
Then('o historico deve registrar a inclusao da inscricao exclusiva', () => cy.get('@inscricaoResponse', { log: false }).then(processarResposta(({ body }) => {
	expect(body.count >= 1 && body.incluiu, 'Historico: inclusao registrada').to.be.true
})))
Then('o historico deve registrar os valores anterior e atual do nome alterado', () => cy.get('@inscricaoResponse', { log: false }).then(processarResposta(({ body }) => {
	expect(body.count >= 2 && body.incluiu && body.alterouNome, 'Historico: inclusao e alteracao com valores anterior e atual').to.be.true
})))
Then('o historico deve manter a inclusao e registrar a exclusao da inscricao', () => cy.get('@inscricaoResponse', { log: false }).then(processarResposta(({ body }) => {
	expect(body.incluiu && body.excluiu, 'Historico: inclusao e exclusao preservadas').to.be.true
})))
When('consulto duas paginas do historico da inscricao exclusiva', () => {
	estado.paginasHistorico = []
	return cy.wrap(protegerDados([1, 2]), { log: false }).each(processarResposta((page) => request('GET', rota('historico', estado.uuid), { qs: { page, page_size: 1 } }).then(processarResposta(resumirHistorico)).then(processarResposta(({ body }) => {
		estado.paginasHistorico.push(body)
	}))))
})
Then('as paginas do historico devem conter registros distintos da mesma inscricao', () => {
	const [primeira, segunda] = estado.paginasHistorico
	expect(primeira.ids.length === 1 && segunda.ids.length === 1, 'Historico: um registro por pagina').to.be.true
	expect(primeira.count === segunda.count && primeira.count >= 2, 'Historico: total consistente entre paginas').to.be.true
	expect(primeira.ids[0] !== segunda.ids[0], 'Historico: paginas sem registros repetidos').to.be.true
	expect(primeira.proximaPagina && segunda.paginaAnterior, 'Historico: navegacao entre paginas').to.be.true
})
When('atualizo a inscricao exclusiva com {string}', (metodo) => {
	estado.nomeAtualizado = `${estado.payload.nome_participante} atualizado`
	return resposta(request(metodo, `${estado.uuid}/`, { body: metodo === 'PUT' ? { ...estado.payload, nome_participante: estado.nomeAtualizado } : { nome_participante: estado.nomeAtualizado } }))
})
Then('a alteracao da inscricao deve persistir preservando os demais campos', () => {
	cy.get('@inscricaoResponse', { log: false }).then(processarResposta(({ body }) => contrato(body, 'InscricaoCadastro')))
	return request('GET', `${estado.uuid}/`).then(processarResposta((res) => {
		status(res, 200)
		contrato(res.body, 'InscricaoDetalhe')
		expect(res.body.nome_participante === estado.nomeAtualizado, 'res.body.nome_participante: igualdade esperada').to.be.true
		for (const [campo, valor] of Object.entries(estado.original)) if (!['nome_participante', 'atualizado_em'].includes(campo)) expect(Cypress._.isEqual(res.body[campo], valor), campo).to.be.true
	}))
})
When('cancelo a inscricao exclusiva', () => resposta(request('POST', `${estado.uuid}/cancelar/`)))
When('reativo a inscricao exclusiva', () => resposta(request('POST', `${estado.uuid}/reativar/`)))
Then('a inscricao deve estar persistida com status {string}', (esperado) => {
	cy.get('@inscricaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"]["status"])).should(processarResposta((valor) => expect(valor === esperado, 'Contrato da API: igualdade esperada').to.be.true))
	return request('GET', `${estado.uuid}/`).then(processarResposta((res) => {
		status(res, 200)
		contrato(res.body, 'InscricaoDetalhe')
		expect(res.body.status === esperado, 'res.body.status: igualdade esperada').to.be.true
		expect(incluiValores(res.body, estado.payload), 'res.body: campos esperados preservados').to.be.true
	}))
})
When('excluo a inscricao exclusiva', () => resposta(request('DELETE', `${estado.uuid}/`)))
Then('a inscricao excluida deve ser informada como nao encontrada', () => {
	cy.get('@inscricaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(estaVazio(valor), 'Contrato da API: vazio').to.be.true))
	return request('GET', `${estado.uuid}/`).then(processarResposta((res) => {
		status(res, 400)
		expect(Cypress._.isEqual(res.body, { detalhe: 'Inscrição não encontrada.' }), 'res.body: igualdade esperada').to.be.true
	}))
})
When('filtro inscricoes pelo nome exclusivo', () => resposta(request('GET', '', { qs: { nome_participante: estado.payload.nome_participante, page_size: 1 } })))
Then('a lista paginada deve conter apenas a inscricao exclusiva', () => cy.get('@inscricaoResponse', { log: false }).then(processarResposta(({ body }) => {
	expect(body.count === 1, 'body.count: igualdade esperada').to.be.true
	expect(Array.isArray(body.results) && body.results != null && body.results.length === 1, 'body.results: tipo array; quantidade esperada').to.be.true
	contrato(body.results[0], 'InscricaoListagem')
	expect(body.results[0].uuid === estado.uuid, 'body.results[0].uuid: igualdade esperada').to.be.true
})))
When('busco inscricoes sem correspondencia', () => resposta(request('GET', '', { qs: { nome_participante: `Inexistente-${Date.now()}-${Cypress._.random(100000, 999999)}` } })))
Then('a lista de inscricoes deve estar vazia', () => cy.get('@inscricaoResponse', { log: false }).then(processarResposta(({ body }) => {
	expect(body.count === 0, 'body.count: igualdade esperada').to.be.true
	expect(Cypress._.isEqual(body.results, []), 'body.results: igualdade esperada').to.be.true
})))
When('consulto o recurso de inscricoes {string}', (nome) => resposta(request('GET', rota(nome))))
Then('o recurso de inscricoes {string} deve respeitar o contrato', (nome) => cy.get('@inscricaoResponse', { log: false }).then(processarResposta(({ body }) => {
	if (['polos-elegiveis', 'polos-oficiais'].includes(nome)) {
		expect(typeof body.count === 'number' && body.count >= 0, 'body.count: tipo number; limite minimo').to.be.true
		expect(Array.isArray(body.results), 'body.results: tipo array').to.be.true
		body.results.forEach((polo) => contrato(polo, 'PoloElegivel'))
	} else {
		contrato(body, 'ValoresChoicesResponse')
		campos.ValoresChoicesResponse.forEach((campo) => {
			expect(Array.isArray(body[campo]) && !estaVazio(body[campo]), campo).to.be.true
			body[campo].forEach((item) => expect(ehObjeto(item) && !estaVazio(item), 'item: tipo object; nao vazio').to.be.true)
		})
	}
})))
When('acesso inscricoes com {string} em {string} com token {string}', (metodo, nome, token) => {
	cy.clearCookies()
	return resposta(request(metodo, rota(nome), ['POST', 'PUT', 'PATCH'].includes(metodo) ? { body: {} } : {}, token === 'ausente' ? null : 'token-invalido'))
})
When('acesso inscricao inexistente com {string} em {string}', (metodo, nome) => resposta(request(metodo, rota(nome), ['PUT', 'PATCH'].includes(metodo) ? { body: {} } : {})))
Then('a inscricao deve responder com status {int}', (esperado) => cy.get('@inscricaoResponse', { log: false }).then(processarResposta((res) => status(res, esperado))))
When('envio a violacao de inscricao {string} por POST PUT e PATCH', (regra) => {
	const erros = {
		'email invalido': { email: 'email-invalido' }, 'data invalida': { data_nascimento: '2020-02-30' },
		'nome longo': { nome_participante: 'X'.repeat(256) }, 'tipo invalido': { tipo_estudante: 'INVALIDO' },
		'grupo invalido': { grupo: 'INVALIDO' }, 'polo inexistente': { polo: inexistente },
	}
	expect(erros != null && Object.hasOwn(erros, regra), 'erros: chave mapeada').to.be.true
	return cy.wrap(protegerDados(['POST', 'PUT', 'PATCH']), { log: false }).each(processarResposta((method) => request(method, method === 'POST' ? '' : `${estado.uuid}/`, {
		body: method === 'PATCH' ? erros[regra] : { ...estado.payload, ...erros[regra] },
	}).then(processarResposta(registrar)).then(processarResposta((res) => { estado.respostas.push({ method, res }) }))))
})
Then('as operacoes de inscricao devem retornar 400 e preservar os dados', () => {
	estado.respostas.forEach(({ method, res }) => {
		expect(res.status === 400, `${method}: status HTTP`).to.be.true
		expect(!estaVazio(res.body), 'res.body: nao vazio').to.be.true
	})
	return request('GET', `${estado.uuid}/`).then(processarResposta((res) => {
		status(res, 200)
		expect(Cypress._.isEqual(res.body, estado.original), 'res.body: igualdade esperada').to.be.true
	}))
})
Then('a resposta deve indicar inscricao nao encontrada', () => cy.get('@inscricaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(Cypress._.isEqual(valor, { detalhe: 'Inscrição não encontrada.' }), 'Contrato da API: igualdade esperada').to.be.true)))

When('consulto os polos de inscricoes {string} sem paginacao', (nome) => resposta(request('GET', rota(nome), { qs: { desabilita_paginacao: true } })))
Then('os polos de inscricoes devem ser retornados sem paginacao', () => cy.get('@inscricaoResponse', { log: false }).then(processarResposta(({ body }) => {
	expect(Array.isArray(body), 'body: tipo array').to.be.true
	body.forEach((polo) => contrato(polo, 'PoloElegivel'))
})))
Then('a resposta de consulta do participante deve informar um erro', () => cy.get('@inscricaoResponse', { log: false }).then(processarResposta(({ body }) => {
	expect(ehObjeto(body) && !estaVazio(body), 'body: tipo object; nao vazio').to.be.true
})))
