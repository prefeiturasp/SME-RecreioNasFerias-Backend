const uuidValido = (valor) => typeof valor === 'string' && /^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i.test(valor)
const recursos = ['inscricoes', 'definicoes-polos', 'polos', 'edicoes']

const extrairCriados = ({ method, url, status, body, payload }, baseUrl) => {
  const base = new URL(baseUrl)
  const destino = new URL(url, base)
  if (base.hostname !== 'qa-recreionasferias.sme.prefeitura.sp.gov.br' || destino.origin !== base.origin || method.toUpperCase() !== 'POST') return []
  const recurso = recursos.find((nome) => destino.pathname === `/api/v1/${nome}/`)
  if (status === 201 && recurso && uuidValido(body?.uuid)) return [{ recurso, uuid: body.uuid }]
  if (status === 201 && destino.pathname === '/api/v1/definicoes-polos/vincular-em-massa/' && Array.isArray(body?.criadas)) {
    return body.criadas.filter((item) => uuidValido(item.uuid) && payload?.polos?.includes(item.polo) && item.edicao === payload.edicao)
      .map((item) => ({ recurso: 'definicoes-polos', uuid: item.uuid }))
  }
  return []
}

module.exports = { extrairCriados, recursos, uuidValido }
