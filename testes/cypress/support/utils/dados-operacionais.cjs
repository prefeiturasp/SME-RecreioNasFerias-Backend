const { resumirResposta, ehResumoResposta } = require('./resposta.cjs')
let dados = new WeakMap()
const referencia = (valor) => valor !== null && (typeof valor === 'object' || typeof valor === 'function')
const preservarResposta = (valor) => {
  if (ehResumoResposta(valor)) return valor
  const resumo = resumirResposta(valor)
  dados.set(resumo, valor)
  return resumo
}
const processarResposta = (callback) => (entrada, ...args) => {
  const original = referencia(entrada) && dados.has(entrada) ? dados.get(entrada) : entrada
  const resultado = callback(original, ...args)
  if (resultado === undefined || typeof resultado === 'boolean' || typeof resultado === 'number' || resultado === null) return resultado
  if (typeof chai !== 'undefined' && resultado instanceof chai.Assertion) return undefined
  if (typeof Cypress !== 'undefined' && Cypress.isCy(resultado)) return resultado
  if (resultado instanceof Promise) return resultado.then(preservarResposta)
  if (ehResumoResposta(resultado)) return resultado
  if (referencia(resultado) && dados.has(resultado)) return resultado
  return preservarResposta(resultado)
}
const limparDadosOperacionais = () => { dados = new WeakMap() }
const protegerDados = (valor) => Array.isArray(valor) ? valor.map(preservarResposta) : preservarResposta(valor)
module.exports = { preservarResposta, processarResposta, limparDadosOperacionais, protegerDados }
