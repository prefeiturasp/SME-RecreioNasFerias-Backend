const { preservarResposta, processarResposta, protegerDados } = require('../utils/dados-operacionais.cjs')
const { obterToken } = require('../utils/sessao.cjs')
const { ehObjeto, possuiCampos, estaVazio, incluiValores, mesmosMembros } = require('../utils/contratos.cjs')
const { expectSeguro: expect } = require('../utils/assertions.cjs')
const { Given, When, Then, Before, After } = require('@badeball/cypress-cucumber-preprocessor')
const { autenticarNaApi, validarToken } = require('./autenticacao.cjs')
const campos = require('../../fixtures/definicoes_polos_campos.json')



const uuidInexistente = '00000000-0000-0000-0000-000000000000'
const raiz = '/api/v1/definicoes-polos/'
let contexto

Before({ tags: '@definicoes_polos' }, () => {
	contexto = { polos: [], edicoes: [], definicoes: [], limpeza: [] }
})

const requisitar = (method, path, options = {}, autenticado = true) => cy.request({
	method,
	url: `${Cypress.env('api_base_url').replace(/\/$/, '')}${path}`,
	failOnStatusCode: false, log: false,
	...(autenticado ? { headers: { Authorization: `Bearer ${contexto.token}` } } : {}),
	...options,
}).then(preservarResposta)

const validarStatus = (response, status) => {
	expect(response.status === status, `HTTP esperado: ${status}`).to.be.true
}

const validarCampos = (objeto, contrato) => {
	expect(ehObjeto(objeto), 'objeto: tipo object').to.be.true
	expect(possuiCampos(objeto, campos[contrato]), 'objeto: campos obrigatorios do contrato').to.be.true
}

const autenticar = () => autenticarNaApi().then(processarResposta(() => {
	validarToken(obterToken())
	contexto.token = obterToken()
}))


const registrar = (response, recurso) => {
	if (response.status === 201 && response.body.uuid) {
		contexto.limpeza.push(`/api/v1/${recurso}/${response.body.uuid}/`)
	}
	validarStatus(response, 201)
	expect(typeof response.body.uuid === 'string' && !estaVazio(response.body.uuid), 'response.body.uuid: tipo string; nao vazio').to.be.true
	return response.body
}

After({ tags: '@definicoes_polos' }, () => {
	if (!contexto.token) return
	const falhas = []

	return cy.wrap(protegerDados([...contexto.limpeza].reverse()), { log: false }).each(processarResposta((path) => {
		return requisitar('DELETE', path).then(processarResposta((response) => {
			const ausente = response.status === 400 && response.body?.detalhe === 'Definição de Polo não encontrada.'
			if (![204, 404].includes(response.status) && !ausente) falhas.push(`${path}: HTTP ${response.status}`)
		}))
	})).then(processarResposta(() => expect(estaVazio(falhas), 'Falhas na limpeza dos dados exclusivos').to.be.true))
})

const criarDados = () => autenticar().then(processarResposta(() => {
	return requisitar('GET', '/api/v1/edicoes/').then(processarResposta((response) => {
		validarStatus(response, 200)
		expect(Array.isArray(response.body), 'response.body: tipo array').to.be.true
		const maiorFim = response.body.reduce((maior, item) => [maior, item.data_fim, item.inscricoes_fim].sort().pop(), '2030-01-01')
		const data = new Date(`${maiorFim}T00:00:00Z`)
		const dia = (offset) => new Date(data.getTime() + offset * 86400000).toISOString().slice(0, 10)
		const identificador = `${Date.now()}-${Cypress._.random(100000, 999999)}`
		return cy.wrap(protegerDados([0, 1]), { log: false }).each(processarResposta((indice) => {
			const inicio = 1 + indice * 10
			return requisitar('POST', '/api/v1/edicoes/', { body: {
				nome: `Definicoes automatizadas ${identificador}-${indice}`,
				data_inicio: dia(inicio + 2), data_fim: dia(inicio + 7),
				inscricoes_inicio: dia(inicio), inscricoes_fim: dia(inicio + 1),
			} }).then(processarResposta((res) => { contexto.edicoes.push(registrar(res, 'edicoes')) }))
		})).then(processarResposta(() => cy.wrap(protegerDados([0, 1]), { log: false }).each(processarResposta((indice) => {
			return requisitar('POST', '/api/v1/polos/', { body: {
				codigo_eol: String(Cypress._.random(1000000, 9999999)),
				nome_polo: `Polo definicoes ${identificador}-${indice}`,
				nome_osc: 'OSC automatizada', dre_nome: 'DRE automatizada',
				dre_codigo_eol: `TESTE-${identificador}-${indice}`, tipo_ue: indice ? 'CEI' : 'EMEF',
				quantidade_maxima_alunos: 100, tipo: 'oficial', gestao: indice ? 'parceira' : 'direta',
				ponto_focal_nome: 'Contato de teste', ponto_focal_email: 'teste@example.com', ponto_focal_telefone: '11999999999',
			} }).then(processarResposta((res) => { contexto.polos.push(registrar(res, 'polos')) }))
		}))))
	}))
}))

const payload = (indice = 0) => ({
	polo: contexto.polos[indice].uuid, edicao: contexto.edicoes[0].uuid,
	tipo: indice ? 'reserva' : 'pendente', projecao_inscritos: 20,
})

const criarDefinicao = (indice = 0) => requisitar('POST', raiz, { body: payload(indice) }).then(processarResposta((response) => {
	contexto.definicoes.push(registrar(response, 'definicoes-polos'))
	return response
}))

const detalhe = (indice = 0) => `${raiz}${contexto.definicoes[indice].uuid}/`
const rota = (nome) => nome === 'lista' ? raiz : nome === 'detalhe' ? `${raiz}${uuidInexistente}/` : `${raiz}${nome}/`
const responder = (chain) => chain.as('definicoesResponse')

Given('que estou autenticado para gerenciar definicoes de polos', autenticar)
Given('que existem polos e edicoes exclusivos para definir participacoes', criarDados)
Given('que existe uma definicao de polo exclusiva para o teste', () => criarDados().then(processarResposta(() => criarDefinicao())))
Given('que existem duas definicoes de polos exclusivas para o teste', () => criarDados()
  .then(processarResposta(() => criarDefinicao(0)))
  .then(processarResposta(() => criarDefinicao(1)))
  .then(processarResposta(() => requisitar('PATCH', detalhe(1), { body: { tipo: 'reserva' } })))
  .then(processarResposta((res) => {
    validarStatus(res, 200)
    expect(res.body.tipo === 'reserva', 'Segundo vinculo preparado como reserva').to.be.true
    contexto.definicoes[1].tipoPreparado = res.body.tipo
  })))

When('consulto as definicoes de polos com paginacao', () => responder(requisitar('GET', raiz, { qs: { page_size: 2 } })))
When('filtro as definicoes pela edicao e codigo EOL do teste', () => responder(requisitar('GET', raiz, {
	qs: { edicao: contexto.edicoes[0].uuid, busca: contexto.polos[0].codigo_eol, desabilita_paginacao: true },
})))
When('vinculo o primeiro polo a primeira edicao', () => responder(criarDefinicao()))
When('consulto a definicao de polo do teste', () => responder(requisitar('GET', detalhe())))
When('atualizo a definicao de polo com {string}', (metodo) => {
	contexto.alteracoes = { projecao_inscritos: 35, tipo: 'reserva' }
	return responder(requisitar(metodo, detalhe(), { body: metodo === 'PUT' ? { ...payload(), ...contexto.alteracoes } : contexto.alteracoes }))
})
When('excluo a definicao de polo do teste', () => responder(requisitar('DELETE', detalhe())))
When('consulto o historico do polo do teste', () => responder(requisitar('GET', `${raiz}historico/`, { qs: { polo: contexto.polos[0].uuid } })))
When('consulto o historico sem informar um polo', () => responder(requisitar('GET', `${raiz}historico/`)))
When('consulto uma definicao de polo inexistente', () => responder(requisitar('GET', rota('detalhe'))))

When('vinculo os polos do teste em massa', () => responder(requisitar('POST', `${raiz}vincular-em-massa/`, { body: {
	polos: contexto.polos.map((polo) => polo.uuid), edicao: contexto.edicoes[0].uuid, projecao_inscritos: 20,
} }).then(processarResposta((response) => {
	if (Array.isArray(response.body.criadas)) {
		response.body.criadas.forEach((item) => {
			if (contexto.polos.some((polo) => polo.uuid === item.polo) && item.uuid) {
				contexto.limpeza.push(`${raiz}${item.uuid}/`)
				contexto.definicoes.push(item)
			}
		})
	}
	return response
}))))

When('altero a edicao das definicoes em massa', () => responder(requisitar('POST', `${raiz}alterar-edicao-em-massa/`, { body: {
	definicoes: contexto.definicoes.map((item) => item.uuid), edicao_destino: contexto.edicoes[1].uuid,
} })))
When('altero o tipo dos polos em massa', () => responder(requisitar('POST', `${raiz}alterar-tipo-em-massa/`, {
	body: contexto.polos.map((polo) => ({ polo_uuid: polo.uuid, edicao: contexto.edicoes[0].uuid, tipo: 'reserva' })),
})))

When('acesso definicoes de polos com {string} em {string} sem token', (metodo, nome) => {
	cy.clearCookies()
	return responder(requisitar(metodo, rota(nome), ['POST', 'PUT', 'PATCH'].includes(metodo) ? { body: {} } : {}, false))
})
When('envio um payload invalido para definicoes em {string}', (nome) => responder(requisitar('POST', rota(nome), {
	body: nome === 'alterar-tipo-em-massa' ? [{}] : {},
})))
When('envio uma projecao negativa com {string}', (metodo) => responder(requisitar(metodo, detalhe(), {
	body: metodo === 'PUT' ? { ...payload(), projecao_inscritos: -1 } : { projecao_inscritos: -1 },
})))

Then('a resposta de definicoes de polos deve ter status {int}', (status) => cy.get('@definicoesResponse', { log: false }).then(processarResposta((res) => validarStatus(res, status))))
Then('a listagem de definicoes deve respeitar o contrato paginado', () => cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).then(processarResposta((body) => {
	expect(possuiCampos(body, ['count', 'results']), 'body: campos obrigatorios do contrato').to.be.true
	expect(typeof body.count === 'number' && body.count >= 0, 'body.count: tipo number; limite minimo').to.be.true
	expect(Array.isArray(body.results) && body.results != null && body.results.length <= 2, 'body.results: tipo array; limite maximo').to.be.true
	body.results.forEach((item) => validarCampos(item, 'PoloComDefinicao'))
})))
Then('a listagem deve conter apenas a definicao do teste', () => cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).then(processarResposta((body) => {
	expect(Array.isArray(body) && body != null && body.length === 1, 'body: tipo array; quantidade esperada').to.be.true
	validarCampos(body[0], 'PoloComDefinicao')
	expect(
	  incluiValores(body[0], { polo_uuid: contexto.polos[0].uuid, edicao_uuid: contexto.edicoes[0].uuid, definicao_uuid: contexto.definicoes[0].uuid }),
	  'body[0]: campos esperados preservados'
	).to.be.true
})))
Then('a definicao criada deve corresponder aos dados enviados', () => cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).then(processarResposta((body) => {
	validarCampos(body, 'DefinicaoPolo')
	expect(incluiValores(body, payload()), 'body: campos esperados preservados').to.be.true
})))
Then('o detalhe deve identificar o polo e a edicao do teste', () => cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).then(processarResposta((body) => {
	validarCampos(body, 'DefinicaoPoloDetalhamento')
	expect(body.uuid === contexto.definicoes[0].uuid, 'body.uuid: igualdade esperada').to.be.true
	expect(body.polo.uuid === contexto.polos[0].uuid, 'body.polo.uuid: igualdade esperada').to.be.true
	expect(
	  incluiValores(body, { ponto_focal_nome: 'Contato de teste', ponto_focal_email: 'teste@example.com', ponto_focal_telefone: '11999999999' }),
	  'body: campos esperados preservados'
	).to.be.true
	expect(body.edicao.uuid === contexto.edicoes[0].uuid, 'body.edicao.uuid: igualdade esperada').to.be.true
})))
Then('as alteracoes da definicao devem estar persistidas', () => {
	cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(incluiValores(valor, contexto.alteracoes), 'Contrato da API: campos esperados preservados').to.be.true))
	return requisitar('GET', detalhe()).then(processarResposta((res) => {
		validarStatus(res, 200)
		expect(incluiValores(res.body, contexto.alteracoes), 'res.body: campos esperados preservados').to.be.true
	}))
})
Then('a definicao excluida nao deve ser encontrada', () => {
	cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(estaVazio(valor), 'Contrato da API: vazio').to.be.true))
	return requisitar('GET', detalhe()).then(processarResposta((res) => {
		validarStatus(res, 400)
		expect(Cypress._.isEqual(res.body, { detalhe: 'Definição de Polo não encontrada.' }), 'res.body: igualdade esperada').to.be.true
	}))
})
Then('o historico deve conter a participacao criada', () => cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).then(processarResposta((body) => {
	expect(Array.isArray(body.results) && body.results != null && body.results.length === 1, 'body.results: tipo array; quantidade esperada').to.be.true
	validarCampos(body.results[0], 'DefinicaoPoloHistorico')
	expect(body.results[0].uuid === contexto.definicoes[0].uuid, 'body.results[0].uuid: igualdade esperada').to.be.true
	expect(body.results[0].edicao.uuid === contexto.edicoes[0].uuid, 'body.results[0].edicao.uuid: igualdade esperada').to.be.true
})))

const verificarVinculos = (edicao, tipo) => cy.wrap(protegerDados(contexto.definicoes), { log: false }).each(processarResposta((item) => {
	return requisitar('GET', `${raiz}${item.uuid}/`).then(processarResposta((res) => {
		validarStatus(res, 200)
		expect(res.body.polo.uuid === item.polo, 'res.body.polo.uuid: igualdade esperada').to.be.true
		expect(res.body.edicao.uuid === edicao, 'res.body.edicao.uuid: igualdade esperada').to.be.true
		if (tipo) expect(res.body.tipo === tipo, 'res.body.tipo: igualdade esperada').to.be.true
	}))
}))
Then('os dois vinculos em massa devem estar persistidos', () => {
	cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).then(processarResposta((body) => {
		expect(Array.isArray(body.criadas) && body.criadas != null && body.criadas.length === 2, 'body.criadas: tipo array; quantidade esperada').to.be.true
		expect(Cypress._.isEqual(body.ignorados, []), 'body.ignorados: igualdade esperada').to.be.true
		expect(
		  mesmosMembros(
		    body.criadas.map((item) => item.polo),
		    contexto.polos.map((polo) => polo.uuid)
		  ),
		  'resposta: mesmos elementos esperados'
		).to.be.true
		body.criadas.forEach((item) => validarCampos(item, 'DefinicaoPolo'))
	}))
	return verificarVinculos(contexto.edicoes[0].uuid)
})
Then('as duas definicoes devem pertencer a edicao de destino', () => verificarVinculos(contexto.edicoes[1].uuid))
Then('os dois polos devem ter o tipo atualizado na edicao', () => {
	cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).then(processarResposta((body) => {
		expect(Array.isArray(body.alterados) && body.alterados != null && body.alterados.length === 2, 'body.alterados: tipo array; quantidade esperada').to.be.true
		expect(Cypress._.isEqual(body.ignorados, []), 'body.ignorados: igualdade esperada').to.be.true
		expect(
		  mesmosMembros(
		    body.alterados.map((item) => item.polo_uuid),
		    contexto.polos.map((polo) => polo.uuid)
		  ),
		  'resposta: mesmos elementos esperados'
		).to.be.true
	}))
	return verificarVinculos(contexto.edicoes[0].uuid, 'reserva')
})
Then('a resposta de definicoes deve informar erros de validacao', () => cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(!estaVazio(valor), 'Contrato da API: nao vazio').to.be.true)))
Then('a projecao original da definicao deve ser preservada', () => {
	cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"]["detalhe"])).should(processarResposta((valor) => expect(typeof valor === 'string', 'Contrato da API: tipo string').to.be.true)).should(processarResposta((valor) => expect(!estaVazio(valor), 'Contrato da API: nao vazio').to.be.true))
	return requisitar('GET', detalhe()).then(processarResposta((res) => {
		validarStatus(res, 200)
		expect(res.body.projecao_inscritos === 20, 'res.body.projecao_inscritos: igualdade esperada').to.be.true
	}))
})

Then('a resposta deve indicar definicao de polo nao encontrada', () => cy.get('@definicoesResponse', { log: false }).then(processarResposta((resposta) => resposta["body"])).should(processarResposta((valor) => expect(Cypress._.isEqual(valor, { detalhe: 'Definição de Polo não encontrada.' }), 'Contrato da API: igualdade esperada').to.be.true)))

When('acesso definicoes com {string} em {string} com token invalido', (metodo, nome) => {
  cy.clearCookies()
  return responder(requisitar(metodo, rota(nome), { headers: { Authorization: 'Bearer token-invalido' }, ...(['POST', 'PUT', 'PATCH'].includes(metodo) ? { body: {} } : {}) }, false))
})
When('filtro as definicoes exclusivas por {string}', (filtro) => {
  const polo = contexto.polos[0]
  const filtros = { dre: { dre_codigos_eol: [polo.dre_codigo_eol] }, gestao: { gestao: polo.gestao }, tipo_polo: { tipo_polo: 'pendente' }, tipo_ue: { tipo_ue: polo.tipo_ue } }
  const qs = { edicao: contexto.edicoes[0].uuid, ...filtros[filtro] }
  if (filtro !== 'tipo_polo') return responder(requisitar('GET', raiz, { qs: { ...qs, desabilita_paginacao: true } }))

  const diagnostico = { consulta: qs, vinculos: [], paginada: null, semPaginacao: null }
  const resumir = (item) => ({ polo_uuid: item.polo_uuid, definicao_uuid: item.definicao_uuid, edicao_uuid: item.edicao_uuid, tipo: item.tipo_polo_edicao })
  const salvar = () => cy.writeFile('cypress/results/conferencia-tipo-polo.json', diagnostico, { log: false })
  return cy.wrap(protegerDados(contexto.definicoes), { log: false }).each(processarResposta((item, indice) => {
    return requisitar('GET', raiz + item.uuid + '/').then(processarResposta((res) => {
      validarStatus(res, 200)
      diagnostico.vinculos.push({ uuid: item.uuid, tipoEnviado: payload(indice).tipo, tipoCriado: item.tipo, tipoPreparado: item.tipoPreparado || item.tipo, tipoPersistido: res.body.tipo, polo: res.body.polo?.uuid, edicao: res.body.edicao?.uuid })
    }))
  })).then(processarResposta(() => requisitar('GET', raiz, { qs: { ...qs, page_size: 100, desabilita_paginacao: false } }))).then(processarResposta((res) => {
    diagnostico.paginada = { status: res.status, count: res.body.count, next: res.body.next, registros: Array.isArray(res.body.results) ? res.body.results.map(resumir) : null }
    return requisitar('GET', raiz, { qs: { ...qs, desabilita_paginacao: true } })
  })).then(processarResposta((res) => {
    diagnostico.semPaginacao = { status: res.status, registros: Array.isArray(res.body) ? res.body.map(resumir) : null }
    return salvar().then(processarResposta(() => {
      diagnostico.vinculos.forEach((item, indice) => {
        expect(item.tipoPreparado === item.tipoEnviado, 'Tipo preparado antes do filtro no vinculo ' + indice).to.be.true
        expect(item.tipoPersistido === item.tipoEnviado, 'Tipo persistido do vinculo ' + indice).to.be.true
        expect(item.polo === contexto.polos[indice].uuid, 'item.polo: igualdade esperada').to.be.true
        expect(item.edicao === contexto.edicoes[0].uuid, 'item.edicao: igualdade esperada').to.be.true
      })
      expect(diagnostico.paginada.status === 200, 'HTTP paginado').to.be.true
      expect(diagnostico.semPaginacao.status === 200, 'HTTP sem paginacao').to.be.true
      expect(Array.isArray(diagnostico.paginada.registros), 'Registros paginados').to.be.true
      expect(Array.isArray(diagnostico.semPaginacao.registros), 'Registros sem paginacao').to.be.true
      expect(mesmosMembros(diagnostico.semPaginacao.registros, diagnostico.paginada.registros, Cypress._.isEqual), 'Consistencia entre as duas consultas').to.be.true
      expect(diagnostico.paginada.count === 1, 'Quantidade filtrada com paginacao').to.be.true
      expect(diagnostico.paginada.registros != null && diagnostico.paginada.registros.length === 1, 'diagnostico.paginada.registros: quantidade esperada').to.be.true
      expect(
        incluiValores(diagnostico.paginada.registros[0], { polo_uuid: polo.uuid, edicao_uuid: qs.edicao, tipo: 'pendente' }),
        'diagnostico.paginada.registros[0]: campos esperados preservados'
      ).to.be.true
      return res
    }))
  })).as('definicoesResponse')
})
When('consulto o historico exclusivo com limite de um registro', () => responder(requisitar('GET', raiz + 'historico/', { qs: { polo: contexto.polos[0].uuid, page: 1, page_size: 1 } })))
Then('o historico paginado deve indicar um unico registro', () => cy.get('@definicoesResponse', { log: false }).then(processarResposta(({ body }) => {
  expect(body.count === 1, 'body.count: igualdade esperada').to.be.true
  expect(body.next === null, 'body.next: igualdade esperada').to.be.true
  expect(body.previous === null, 'body.previous: igualdade esperada').to.be.true
})))
When('acesso definicao inexistente com {string}', (metodo) => responder(requisitar(metodo, rota('detalhe'), ['PUT', 'PATCH'].includes(metodo) ? { body: {} } : {})))
