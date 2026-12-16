const { preservarResposta, processarResposta, protegerDados } = require('../utils/dados-operacionais.cjs')
const { obterToken } = require('../utils/sessao.cjs')
const { possuiCampos, incluiValores, estaVazio, mesmosMembros } = require('../utils/contratos.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { Given, When, Then, Before, After } = require('@badeball/cypress-cucumber-preprocessor')
const { autenticarNaApi } = require('./autenticacao.cjs')
const campos = require('../../fixtures/polos_campos.json')
const inexistente = '00000000-0000-0000-0000-000000000000'
let estado

Before({ tags: '@polos_validacoes' }, () => { estado = { criados: [], polos: [], payloads: [], respostas: [] } })
const request = (method, path = '', options = {}, token = estado.token) => cy.request({
	method, url: `${Cypress.env('api_base_url').replace(/\/$/, '')}/api/v1/polos/${path}`,
	failOnStatusCode: false, log: false, ...(token ? { headers: { Authorization: `Bearer ${token}` } } : {}), ...options,
}).then(preservarResposta)
const status = (res, esperado) => expect(res.status === esperado, `HTTP esperado: ${esperado}`).to.be.true
const contrato = (body, nome) => expect(possuiCampos(body, campos[nome]), 'body: campos obrigatorios do contrato').to.be.true
const registrar = (res) => {
	if (res.status === 201 && res.body.uuid) estado.criados.push(res.body.uuid)
	return res
}
const autenticar = () => autenticarNaApi().then(processarResposta(() => { estado.token = obterToken() }))
When('cadastro e atualizo polos com nome repetido {string}', (variacao) => {
	estado.nomeRepetido = variacao === 'em maiusculas' ? estado.polos[1].nome_polo.toUpperCase() : estado.polos[1].nome_polo
	const codigos = estado.polos.map((polo) => polo.codigo_eol)
	let codigo
	do { codigo = String(Cypress._.random(1000000, 9999999)) } while (codigos.includes(codigo))
	const body = { ...estado.payloads[0], nome_polo: estado.nomeRepetido, codigo_eol: codigo }
	return request('POST', '', { body }).then(processarResposta(registrar)).then(processarResposta((res) => {
		status(res, 201)
		expect(incluiValores(res.body, body), 'res.body: campos esperados preservados').to.be.true
		estado.repetido = res.body
		return request('PUT', `${estado.polos[0].uuid}/`, { body: { ...estado.payloads[0], nome_polo: estado.nomeRepetido } })
	})).then(processarResposta((res) => {
		status(res, 200)
		expect(res.body.nome_polo === estado.nomeRepetido, 'res.body.nome_polo: igualdade esperada').to.be.true
		return request('GET', `${estado.polos[0].uuid}/`)
	})).then(processarResposta((res) => {
		status(res, 200)
		expect(res.body.nome_polo === estado.nomeRepetido, 'res.body.nome_polo: igualdade esperada').to.be.true
		return request('PATCH', `${estado.repetido.uuid}/`, { body: { nome_polo: estado.polos[1].nome_polo } })
	})).then(processarResposta((res) => {
		status(res, 200)
		expect(res.body.nome_polo === estado.polos[1].nome_polo, 'res.body.nome_polo: igualdade esperada').to.be.true
	}))
})
Then('os nomes repetidos devem persistir com codigos EOL distintos', () => {
	const polos = [...estado.polos, estado.repetido]
	expect(new Set(polos.map((polo) => polo.codigo_eol)).size === 3, 'resposta: igualdade esperada').to.be.true
	return cy.wrap(protegerDados(polos), { log: false }).each(processarResposta((polo, indice) => request('GET', `${polo.uuid}/`).then(processarResposta((res) => {
		status(res, 200)
		expect(res.body.codigo_eol === polo.codigo_eol, 'res.body.codigo_eol: igualdade esperada').to.be.true
		expect(res.body.nome_polo === (indice === 0 ? estado.nomeRepetido : estado.polos[1].nome_polo), 'res.body.nome_polo: igualdade esperada').to.be.true
	}))))
})
const rota = (nome) => nome === 'lista' ? '' : nome === 'detalhe' ? `${inexistente}/` : `${nome}/`
After({ tags: '@polos_validacoes' }, () => {
	const falhas = []
	return cy.wrap(protegerDados([...estado.criados].reverse()), { log: false }).each(processarResposta((uuid) => request('DELETE', `${uuid}/`).then(processarResposta((res) => {
		if (![204, 404].includes(res.status)) falhas.push(`${uuid}: HTTP ${res.status}`)
	})))).then(processarResposta(() => expect(estaVazio(falhas), 'Limpeza de polos exclusivos').to.be.true))
})
Given('que autentiquei para validar polos', autenticar)
Given('que existem dois polos exclusivos de validacao', () => autenticar().then(processarResposta(() => {
	estado.marca = `Validacao-${Date.now()}-${Cypress._.random(100000, 999999)}`
	return cy.wrap(protegerDados([0, 1]), { log: false }).each(processarResposta((indice) => {
		const body = {
			codigo_eol: String(Cypress._.random(1000000, 9999999)), nome_polo: `${estado.marca}-polo-${indice}`,
			nome_osc: `${estado.marca}-osc-${indice}`, dre_nome: `DRE teste ${indice}`, dre_codigo_eol: `${estado.marca}-${indice}`,
			tipo_ue: indice ? 'CEI' : 'EMEF', gestao: indice ? 'parceira' : 'direta', tipo: 'pendente',
			quantidade_maxima_alunos: 100,
			ponto_focal_nome: 'Contato de teste', ponto_focal_email: 'teste@example.com', ponto_focal_telefone: '11999999999',
		}
		estado.payloads.push(body)
		return request('POST', '', { body }).then(processarResposta(registrar)).then(processarResposta((res) => {
			status(res, 201)
			contrato(res.body, 'Polo')
			estado.polos.push(res.body)
		}))
	}))
})))
When('valido acesso a polos com {string} em {string} e token {string}', (metodo, nome, token) => {
	cy.clearCookies()
	return request(metodo, rota(nome), ['POST', 'PUT', 'PATCH'].includes(metodo) ? { body: {} } : {}, token === 'ausente' ? null : 'token-invalido').as('polosValidacaoResponse')
})
When('valido polo inexistente com {string}', (metodo) => request(metodo, `${inexistente}/`, ['PUT', 'PATCH'].includes(metodo) ? { body: {} } : {}).as('polosValidacaoResponse'))
Then('a validacao de polos deve retornar {int}', (esperado) => cy.get('@polosValidacaoResponse', { log: false }).then(processarResposta((res) => status(res, esperado))))

When('valido a regra de polos {string} por POST PUT e PATCH', (regra) => {
	const erros = {
		'codigo duplicado': { codigo_eol: estado.polos[1].codigo_eol },
		'codigo curto': { codigo_eol: '12345' }, 'codigo longo': { codigo_eol: '12345678' },
		'nome longo': { nome_polo: 'X'.repeat(256) }, 'capacidade negativa': { quantidade_maxima_alunos: -1 },
		'capacidade nao numerica': { quantidade_maxima_alunos: 'abc' }, 'tipo invalido': { tipo: 'invalido' },
		'gestao invalida': { gestao: 'invalida' }, 'status invalido': { status: 'invalido' },
	}
	expect(erros != null && Object.hasOwn(erros, regra), 'erros: chave mapeada').to.be.true
	return cy.wrap(protegerDados(['POST', 'PUT', 'PATCH']), { log: false }).each(processarResposta((method) => {
		const base = method === 'POST' ? { ...estado.payloads[0], nome_polo: `${estado.marca}-novo`, codigo_eol: String(Cypress._.random(1000000, 9999999)) } : estado.payloads[0]
		return request(method, method === 'POST' ? '' : `${estado.polos[0].uuid}/`, { body: method === 'PATCH' ? erros[regra] : { ...base, ...erros[regra] } }).then(processarResposta(registrar)).then(processarResposta((res) => { estado.respostas.push({ method, res }) }))
	}))
})
Then('as operacoes de polos devem retornar 400 e preservar os dados', () => {
	estado.respostas.forEach(({ method, res }) => {
		expect(res.status === 400, `${method}: status HTTP`).to.be.true
		expect(!estaVazio(res.body), 'res.body: nao vazio').to.be.true
	})
	return cy.wrap(protegerDados(estado.polos), { log: false }).each(processarResposta((polo) => request('GET', `${polo.uuid}/`).then(processarResposta((res) => {
		status(res, 200)
		expect(Cypress._.isEqual(res.body, polo), 'res.body: igualdade esperada').to.be.true
	}))))
})

When('filtro os polos de validacao por {string}', (filtro) => {
	const polo = estado.polos[0]
	const filtros = {
		nome: { busca: polo.nome_polo }, osc: { busca: polo.nome_osc },
		dre: { busca: estado.marca, dre_codigo_eol: polo.dre_codigo_eol },
		tipo_ue: { busca: estado.marca, tipo_ue: polo.tipo_ue },
		gestao: { busca: estado.marca, gestao: polo.gestao },
		combinados: { busca: estado.marca, dre_codigo_eol: polo.dre_codigo_eol, tipo_ue: polo.tipo_ue, gestao: polo.gestao },
	}
	return request('GET', '', { qs: { ...filtros[filtro], desabilita_paginacao: true } }).as('polosValidacaoResponse')
})
Then('o filtro deve retornar apenas o primeiro polo', () => cy.get('@polosValidacaoResponse', { log: false }).then(processarResposta((res) => {
	status(res, 200)
	expect(Array.isArray(res.body) && res.body != null && res.body.length === 1, 'res.body: tipo array; quantidade esperada').to.be.true
	contrato(res.body[0], 'Polo')
	expect(res.body[0].uuid === estado.polos[0].uuid, 'res.body[0].uuid: igualdade esperada').to.be.true
})))
When('consulto duas paginas dos polos de validacao', () => cy.wrap(protegerDados([1, 2]), { log: false }).each(processarResposta((page) => request('GET', '', { qs: { busca: estado.marca, page_size: 1, page } }).then(processarResposta((res) => {
	status(res, 200)
	expect(res.body.count === 2, 'res.body.count: igualdade esperada').to.be.true
	expect(Array.isArray(res.body.results) && res.body.results != null && res.body.results.length === 1, 'res.body.results: tipo array; quantidade esperada').to.be
	  .true
	contrato(res.body.results[0], 'Polo')
	estado.respostas.push(res.body.results[0].uuid)
})))))
Then('as paginas devem conter os dois polos sem repeticao', () => {
	expect(
	  mesmosMembros(
	    estado.respostas,
	    estado.polos.map((polo) => polo.uuid)
	  ),
	  'estado.respostas: mesmos elementos esperados'
	).to.be.true
})
When('busco um polo sem correspondencia', () => request('GET', '', { qs: { busca: `${estado.marca}-inexistente`, desabilita_paginacao: true } }).as('polosValidacaoResponse'))
Then('a busca de polos deve retornar lista vazia', () => cy.get('@polosValidacaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(Cypress._.isEqual(valor, []), 'Contrato da API: igualdade esperada').to.be.true)))

When('verifico a persistencia da criacao e das atualizacoes do polo', () => request('GET', `${estado.polos[0].uuid}/`).then(processarResposta((res) => {
	status(res, 200)
	expect(incluiValores(res.body, estado.payloads[0]), 'res.body: campos esperados preservados').to.be.true
	estado.put = { ...estado.payloads[0], nome_polo: `${estado.marca}-PUT`, quantidade_maxima_alunos: 120, ponto_focal_nome: 'Contato atualizado' }
	return request('PUT', `${estado.polos[0].uuid}/`, { body: estado.put })
})).then(processarResposta((res) => {
	status(res, 200)
	expect(incluiValores(res.body, estado.put), 'res.body: campos esperados preservados').to.be.true
	return request('GET', `${estado.polos[0].uuid}/`)
})).then(processarResposta((res) => {
	status(res, 200)
	expect(incluiValores(res.body, estado.put), 'res.body: campos esperados preservados').to.be.true
	estado.antesPatch = res.body
	return request('PATCH', `${estado.polos[0].uuid}/`, { body: { nome_polo: `${estado.marca}-PATCH` } })
})).then(processarResposta((res) => { status(res, 200); expect(res.body.nome_polo === `${estado.marca}-PATCH`, 'res.body.nome_polo: igualdade esperada').to.be.true })))
Then('o PATCH do polo deve preservar os campos omitidos', () => request('GET', `${estado.polos[0].uuid}/`).then(processarResposta((res) => {
	status(res, 200)
	expect(res.body.nome_polo === `${estado.marca}-PATCH`, 'res.body.nome_polo: igualdade esperada').to.be.true
	for (const [campo, valor] of Object.entries(estado.antesPatch)) if (!['nome_polo', 'atualizado_em'].includes(campo)) expect(Cypress._.isEqual(res.body[campo], valor), campo).to.be.true
})))
When('excluo o polo exclusivo de validacao', () => request('DELETE', `${estado.polos[0].uuid}/`).as('polosValidacaoResponse'))
Then('o polo excluido deve retornar 404', () => {
	cy.get('@polosValidacaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(estaVazio(valor), 'Contrato da API: vazio').to.be.true))
	return request('GET', `${estado.polos[0].uuid}/`).then(processarResposta((res) => status(res, 404)))
})
When('consulto dados da unidade sem codigo EOL', () => request('GET', 'dados-da-unidade/').as('polosValidacaoResponse'))
Then('os dados da unidade sem codigo devem estar vazios', () => cy.get('@polosValidacaoResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).then(processarResposta((body) => {
	contrato(body, 'DadosUnidade')
	Object.entries(body).forEach(([campo, valor]) => expect(valor === '', campo).to.be.true)
})))

When('consulto o recurso auxiliar {string} com parametros de paginacao', (nome) => {
  estado.recursoAuxiliar = nome
  return request('GET', nome + '/', { qs: { page: 1, page_size: 1 } }).as('polosValidacaoResponse')
})
Then('o recurso auxiliar de polos deve retornar uma lista com contrato valido', () => cy.get('@polosValidacaoResponse', { log: false }).then(processarResposta(({ body }) => {
  expect(Array.isArray(body), 'body: tipo array').to.be.true
  const campos = estado.recursoAuxiliar === 'dres' ? ['codigo_dre', 'sigla_dre', 'nome_dre'] : ['codigo', 'descricao_sigla']
  body.forEach((item) => {
    expect(possuiCampos(item, campos), 'item: campos obrigatorios do contrato').to.be.true
    campos.forEach((campo) => expect(!(item[campo] === null) && !(item[campo] === undefined), campo).to.be.true)
  })
})))
When('consulto dados da unidade com codigo EOL configurado', () => {
  const codigo = Cypress.env('eol_codigo_unidade')
  expect(typeof codigo === 'string' && !estaVazio(codigo), 'Configure EOL_CODIGO_UNIDADE com uma unidade valida na EOL').to.be.true
  return request('GET', 'dados-da-unidade/', { qs: { codigo_eol: codigo }, log: false }).as('polosValidacaoResponse')
})
Then('os dados da unidade devem corresponder ao codigo EOL configurado', () => cy.get('@polosValidacaoResponse', { log: false }).then(processarResposta(({ body }) => {
  contrato(body, 'DadosUnidade')
  expect(String(body.codigo_eol) === Cypress.env('eol_codigo_unidade'), 'resposta: igualdade esperada').to.be.true
  expect(typeof body.nome === 'string' && !estaVazio(body.nome), 'body.nome: tipo string; nao vazio').to.be.true
})))

