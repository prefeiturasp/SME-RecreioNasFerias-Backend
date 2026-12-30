const resumos = new WeakSet()
const ehObjeto = (valor) => valor !== null && typeof valor === 'object' && !Array.isArray(valor)
const resumirResposta = (resposta = {}) => {
  const body = resposta?.body
  const contentType = resposta?.headers?.['content-type']
  const allow = resposta?.headers?.allow
  const metodos = typeof allow === 'string' ? allow.split(',').map((item) => item.trim().toUpperCase()) : []
  const resumo = {
    status: Number.isInteger(resposta?.status) ? resposta.status : null,
    body: {
      objeto: ehObjeto(body), array: Array.isArray(body),
      preenchido: body !== null && body !== undefined && (typeof body === 'string' || Array.isArray(body) ? body.length > 0 : ehObjeto(body) ? Object.keys(body).length > 0 : false),
      tokenInformado: typeof body?.token === 'string' && body.token.trim().length > 0,
    },
    headers: {
      'content-type': typeof contentType === 'string' && /^application\/json(?:\s*;|$)/i.test(contentType) ? 'application/json' : null,
      allow: metodos.length && metodos.every((item) => ['GET', 'HEAD', 'OPTIONS', 'POST', 'PUT', 'PATCH', 'DELETE'].includes(item)) ? metodos.join(', ') : null,
    },
  }
  resumos.add(resumo)
  return resumo
}
const ehResumoResposta = (valor) => valor !== null && typeof valor === 'object' && resumos.has(valor)
module.exports = { resumirResposta, ehResumoResposta }
