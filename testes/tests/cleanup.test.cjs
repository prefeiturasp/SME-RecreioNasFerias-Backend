const { test } = require('node:test')
const assert = require('node:assert/strict')
const { extrairCriados } = require('../cypress/support/utils/cleanup-records.cjs')
const { criarLimpeza, instalarLimpeza } = require('../cypress/plugins/cleanup.cjs')
const fs = require('node:fs')
const vm = require('node:vm')

const base = 'https://qa-recreionasferias.sme.prefeitura.sp.gov.br'
const uuid = (n) => `00000000-0000-4000-8000-${String(n).padStart(12, '0')}`
const config = () => ({ isTextTerminal: true, env: { api_base_url: base, api_usuario: 'ficticio', api_senha: 'ficticia' } })
const resposta = (status, body = {}) => ({ status, json: async () => body })
const comLogin = (fetchApi) => async (url, options) => options.method === 'POST' ? resposta(200, { token: 'ficticio' }) : fetchApi(url, options)
const registrar = (limpeza, recurso, n) => limpeza.registrar({ registros: [{ recurso, uuid: uuid(n) }] })

test('registra somente criacoes confirmadas dos recursos permitidos em QA', () => {
  const entrada = { method: 'POST', url: `${base}/api/v1/polos/`, status: 201, body: { uuid: uuid(1) } }
  assert.deepEqual(extrairCriados(entrada, base), [{ recurso: 'polos', uuid: uuid(1) }])
  for (const alteracao of [
    { method: 'GET' }, { method: 'PATCH' }, { status: 400 }, { body: { uuid: '../outro' } },
    { url: 'https://outro.example/api/v1/polos/' }, { url: `${base}/api/v1/servidores/` },
  ]) assert.deepEqual(extrairCriados({ ...entrada, ...alteracao }, base), [])
  assert.deepEqual(extrairCriados(entrada, 'https://producao.example'), [])
})

test('registra criadas em massa sem incluir itens ignorados ou de outros vinculos', () => {
  const entrada = {
    method: 'POST', url: `${base}/api/v1/definicoes-polos/vincular-em-massa/`, status: 201,
    payload: { polos: [uuid(1)], edicao: uuid(2) },
    body: { criadas: [
      { uuid: uuid(3), polo: uuid(1), edicao: uuid(2) },
      { uuid: uuid(4), polo: uuid(9), edicao: uuid(2) },
      { uuid: uuid(5), polo: uuid(1), edicao: uuid(9) },
    ], ignorados: [{ uuid: uuid(6) }] },
  }
  assert.deepEqual(extrairCriados(entrada, base), [{ recurso: 'definicoes-polos', uuid: uuid(3) }])
})

test('exclui somente UUIDs registrados, em ordem de dependencias e sem duplicatas', async () => {
  const chamadas = []
  const limpeza = criarLimpeza(config(), comLogin(async (url, options) => {
    chamadas.push({ url, method: options.method })
    return resposta(204)
  }))
  registrar(limpeza, 'edicoes', 1)
  registrar(limpeza, 'polos', 2)
  registrar(limpeza, 'definicoes-polos', 3)
  registrar(limpeza, 'inscricoes', 4)
  registrar(limpeza, 'polos', 2)
  assert.deepEqual(await limpeza.limpar(), { pendentes: 0, falhas: [] })
  assert.deepEqual(chamadas.map((c) => c.url), ['inscricoes', 'definicoes-polos', 'polos', 'edicoes'].map((r, i) => `${base}/api/v1/${r}/${uuid(4 - i)}/`))
  assert(chamadas.every((c) => c.method === 'DELETE'))
  await limpeza.limpar()
  assert.equal(chamadas.length, 4)
})

test('aceita registros ja excluidos pelos hooks locais', async () => {
  const limpeza = criarLimpeza(config(), comLogin(async (url) => url.includes('/inscricoes/')
    ? resposta(400, { detalhe: 'Inscrição não encontrada.' }) : resposta(404)))
  registrar(limpeza, 'polos', 1)
  registrar(limpeza, 'inscricoes', 2)
  assert.deepEqual(await limpeza.limpar(), { pendentes: 0, falhas: [] })
})

test('continua apos falhas e tenta novamente os registros pendentes', async () => {
  let falhar = true
  const chamadas = []
  const limpeza = criarLimpeza(config(), comLogin(async (url) => {
    chamadas.push(url)
    if (falhar && url.includes('/polos/')) throw new Error('erro simulado com dado sensivel')
    return resposta(204)
  }))
  registrar(limpeza, 'polos', 1)
  registrar(limpeza, 'edicoes', 2)
  const resultado = await limpeza.limpar()
  assert.equal(resultado.pendentes, 1)
  assert(!JSON.stringify(resultado).includes('sensivel'))
  assert.equal(chamadas.length, 2)
  falhar = false
  assert.deepEqual(await limpeza.limpar(), { pendentes: 0, falhas: [] })
  assert.equal(chamadas.length, 3)
})

test('nao trata erro de negocio como exclusao bem sucedida', async () => {
  const limpeza = criarLimpeza(config(), comLogin(async () => resposta(400, { detalhe: 'Outro erro' })))
  registrar(limpeza, 'inscricoes', 1)
  assert.equal((await limpeza.limpar()).pendentes, 1)
})

test('renova token expirado e repete a exclusao', async () => {
  const chamadas = []
  let logins = 0
  const limpeza = criarLimpeza(config(), async (url, options) => {
    chamadas.push(options.method)
    if (options.method === 'POST') return resposta(200, { token: ++logins === 1 ? 'ficticio' : 'renovado' })
    return resposta(options.headers.Authorization === 'Bearer renovado' ? 204 : 401)
  })
  registrar(limpeza, 'polos', 1)
  assert.deepEqual(await limpeza.limpar(), { pendentes: 0, falhas: [] })
  assert.deepEqual(chamadas, ['POST', 'DELETE', 'POST', 'DELETE'])
})

test('recusa recursos, identificadores e ambientes nao permitidos', () => {
  const limpeza = criarLimpeza(config())
  assert.throws(() => registrar(limpeza, 'servidores', 1))
  assert.throws(() => limpeza.registrar({ registros: [{ recurso: 'polos', uuid: '../outro' }], authorization: 'Bearer ficticio' }))
  assert.throws(() => registrar(criarLimpeza({ env: { api_base_url: 'https://outro.example' } }), 'polos', 1))
})

test('preserva os handlers dos plugins e executa a limpeza mesmo se falharem', async () => {
  const eventos = {}
  let exclusoes = 0
  const plugin = instalarLimpeza((evento, handler) => { eventos[evento] = handler }, config(), comLogin(async () => { exclusoes++; return resposta(204) }))
  eventos.task.registrarDadosAutomacao({ registros: [{ recurso: 'polos', uuid: uuid(1) }], authorization: 'Bearer ficticio' })
  let executados = 0
  plugin.on('after:spec', () => { executados++; throw new Error('plugin simulado') })
  plugin.on('after:spec', () => { executados++ })
  plugin.ativar()
  await assert.rejects(eventos['after:spec'](), /plugin simulado/)
  assert.equal(executados, 2)
  assert.equal(exclusoes, 1)
  await eventos['after:run']()
})

test('eventos finais repetem a limpeza e falham se permanecerem pendencias', async () => {
  const eventos = {}
  let chamadas = 0
  const plugin = instalarLimpeza((evento, handler) => { eventos[evento] = handler }, config(), comLogin(async () => { chamadas++; return resposta(403) }))
  eventos.task.registrarDadosAutomacao({ registros: [{ recurso: 'polos', uuid: uuid(1) }], authorization: 'Bearer ficticio' })
  plugin.ativar()
  const erroConsole = console.error
  console.error = () => {}
  try { await eventos['after:spec']() } finally { console.error = erroConsole }
  await assert.rejects(eventos['after:run'](), /1 registro\(s\) pendente\(s\).*HTTP 403/)
  assert.equal(chamadas, 2)
})

const carregarInterceptador = (task) => {
  let callback
  vm.runInNewContext(fs.readFileSync(require.resolve('../cypress/support/utils/cleanup.cjs'), 'utf8'), {
    require: () => ({ extrairCriados }),
    Cypress: { env: () => base, Commands: { overwrite: (nome, fn) => { assert.equal(nome, 'request'); callback = fn } } },
    cy: { task, then: (options, fn) => { assert.equal(options.log, false); return Promise.resolve().then(fn) } },
  })
  return callback
}

test('registra a criacao antes de entregar a resposta aos steps, sem mudar o subject', async () => {
  const ordem = []
  const response = { status: 201, body: { uuid: uuid(1) } }
  const interceptador = carregarInterceptador(async (nome, dados, options) => {
    assert.equal(nome, 'registrarDadosAutomacao')
    assert.equal(dados.registros[0].uuid, uuid(1))
    assert.equal(Object.hasOwn(dados, 'authorization'), false)
    assert.equal(options.log, false)
    ordem.push('registro')
  })
  const resultado = await interceptador(async () => response, {
    method: 'POST', url: `${base}/api/v1/polos/`, headers: { Authorization: 'Bearer ficticio' },
  }).then((valor) => { ordem.push('validacao'); return valor })
  assert.equal(resultado, response)
  assert.deepEqual(ordem, ['registro', 'validacao'])
})

test('consultas e operacoes sem criacao preservam a resposta sem registrar dados', async () => {
  const interceptador = carregarInterceptador(() => { throw new Error('Task inesperada') })
  const response = { status: 200, body: { uuid: uuid(1) } }
  assert.equal(await interceptador(async () => response, `${base}/api/v1/polos/`), response)
})
