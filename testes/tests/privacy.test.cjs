const { test } = require('node:test')
const assert = require('node:assert/strict')
const { diagnosticarUsuarios, diagnosticarPerfis } = require('../cypress/support/utils/contratos-identidade.cjs')
const { ehObjeto, possuiCampos, estaVazio, incluiValores, mesmosMembros } = require('../cypress/support/utils/contratos.cjs')
const { expectSeguro } = require('../cypress/support/utils/assertions.cjs')
const { resumirResposta } = require('../cypress/support/utils/resposta.cjs')

const segredo = 'DADO_PESSOAL_FICTICIO_NAO_EXIBIR'
const usuario = () => ({ uuid: '00000000-0000-4000-8000-000000000001', rf: segredo, nome_completo: segredo, email: segredo, cpf: segredo, unidade_lotacao: segredo, cargo: { descricao: segredo }, perfis: [{ nome: segredo }] })
const pagina = (valor) => ({ count: 1, next: null, previous: null, results: [valor] })

test('diagnostico de usuarios contem apenas regras publicas e booleanos', () => {
  const diagnostico = diagnosticarUsuarios(pagina(usuario()))
  assert(diagnostico.every((item) => item.valido === true))
  assert(!JSON.stringify(diagnostico).includes(segredo))
  assert(diagnostico.every((item) => typeof item.regra === 'string' && typeof item.valido === 'boolean'))
})

test('usuario invalido identifica campo e indice sem expor valores', () => {
  const diagnostico = diagnosticarUsuarios(pagina({ ...usuario(), cpf: { valor: segredo } }))
  const falhas = diagnostico.filter((item) => !item.valido)
  assert.equal(falhas.length, 1)
  assert.match(falhas[0].regra, /Usuario 0: cpf/)
  assert(!JSON.stringify(diagnostico).includes(segredo))
})

test('contratos incompletos e tipos invalidos falham sem excecoes com dados', () => {
  for (const body of [null, [], segredo, {}, { count: 1, next: null, previous: null, results: null }, pagina(null), pagina({}), pagina({ ...usuario(), perfis: null })]) {
    const diagnostico = diagnosticarUsuarios(body)
    assert(diagnostico.some((item) => !item.valido))
    assert(!JSON.stringify(diagnostico).includes(segredo))
  }
})

test('perfis e permissoes sao projetados sem os valores recebidos', () => {
  const perfil = { id: 1, codigo: segredo, nome: segredo, descricao: segredo, permissoes: [{ codigo: segredo, recurso: segredo, nome_recurso: segredo, acao: segredo }] }
  const diagnostico = diagnosticarPerfis([perfil])
  assert(diagnostico.every((item) => item.valido))
  assert(!JSON.stringify(diagnostico).includes(segredo))
  for (const body of [null, [null], [{ ...perfil, permissoes: segredo }], [{ ...perfil, permissoes: [null] }]]) assert(diagnosticarPerfis(body).some((item) => !item.valido))
})

test('predicados preservam validacoes de tipo, campos, vazio e inclusao', () => {
  assert.equal(ehObjeto(null), false)
  assert.equal(ehObjeto([]), false)
  assert.equal(possuiCampos(Object.create({ cpf: segredo }), ['cpf']), false)
  assert.equal(possuiCampos({ cpf: segredo }, ['cpf']), true)
  for (const valor of ['', [], {}]) assert.equal(estaVazio(valor), true)
  for (const valor of [null, 0, false, segredo, [segredo]]) assert.equal(estaVazio(valor), false)
  assert.equal(incluiValores({ cpf: segredo, id: 1 }, { id: 1 }), true)
  assert.equal(incluiValores({ id: 2 }, { id: 1 }), false)
  assert.equal(mesmosMembros([1, 2], [2, 1]), true)
  assert.equal(mesmosMembros([1, 1], [1, 2]), false)
  assert.equal(mesmosMembros([{ id: 1 }], [{ id: 1 }], (a, b) => a.id === b.id), true)
})

test('assercoes recusam objetos ou strings antes de chamar Chai', () => {
  for (const valor of [usuario(), [usuario()], segredo, 200, null]) {
    assert.throws(() => expectSeguro(valor), (erro) => !erro.message.includes(segredo) && !('actual' in erro) && !('expected' in erro))
  }
})

test('resumos excluem credenciais, dados pessoais, cookies e campos desconhecidos', () => {
  for (const body of [
    { token: segredo, refresh: segredo, ...usuario() },
    { access: segredo, refresh_token: segredo, inesperado: { lista: [usuario()] } },
    [usuario()], segredo,
  ]) {
    const resumo = resumirResposta({ status: 200, body, requestHeaders: { Authorization: segredo }, headers: { 'content-type': 'application/json', allow: 'GET', 'set-cookie': segredo }, cookies: [segredo] })
    assert(!JSON.stringify(resumo).includes(segredo))
    assert.equal(resumo.status, 200)
    assert.equal(resumo.headers['content-type'], 'application/json')
    assert(Object.values(resumo.body).every((valor) => typeof valor === 'boolean'))
    assert.equal(resumo.headers.allow, 'GET')
  }
})

test('login informa somente se houve token sem preservar seu valor no resumo', () => {
  const resumo = resumirResposta({ status: 200, body: { token: segredo, ...usuario() } })
  assert.equal(resumo.body.tokenInformado, true)
  assert.equal(Object.hasOwn(resumo.body, 'token'), false)
  assert(!JSON.stringify(resumo).includes(segredo))
})

test('dados operacionais ficam privados e resultados retornados sao resumidos', () => {
  const { preservarResposta, processarResposta, limparDadosOperacionais } = require('../cypress/support/utils/dados-operacionais.cjs')
  const resposta = { status: 200, body: { cpf: segredo, token: segredo } }
  const publico = preservarResposta(resposta)
  assert(!JSON.stringify(publico).includes(segredo))
  let lido = false
  const retorno = processarResposta((privado) => { lido = privado.body.cpf === segredo; return privado.body })(publico)
  assert.equal(lido, true)
  assert(!JSON.stringify(retorno).includes(segredo))
  const primitivo = processarResposta((privado) => privado.body.token)(publico)
  assert(!JSON.stringify(primitivo).includes(segredo))
  limparDadosOperacionais()
  assert.equal(processarResposta((privado) => privado === publico)(publico), true)
})

test('sessao mantem tokens privados e pode ser reiniciada', () => {
  const sessao = require('../cypress/support/utils/sessao.cjs')
  assert.equal(sessao.definirToken(segredo), undefined)
  assert.equal(sessao.definirTokenRenovado(segredo), undefined)
  assert.equal(sessao.obterToken(), segredo)
  assert.equal(sessao.obterTokenRenovado(), segredo)
  sessao.limparSessao()
  assert.equal(sessao.obterToken(), undefined)
  assert.equal(sessao.obterTokenRenovado(), undefined)
})
