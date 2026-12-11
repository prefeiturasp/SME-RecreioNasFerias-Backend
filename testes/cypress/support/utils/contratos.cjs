const ehObjeto = (valor) => valor !== null && typeof valor === 'object' && !Array.isArray(valor)
const possuiCampos = (valor, campos) => ehObjeto(valor) && campos.every((campo) => Object.hasOwn(valor, campo))
const estaVazio = (valor) => {
  if (typeof valor === 'string' || Array.isArray(valor)) return valor.length === 0
  if (ehObjeto(valor)) return Object.keys(valor).length === 0
  return false
}
const incluiValores = (valor, esperado) => ehObjeto(valor) && ehObjeto(esperado) && Object.entries(esperado)
  .every(([campo, conteudo]) => Object.hasOwn(valor, campo) && valor[campo] === conteudo)
const mesmosMembros = (valor, esperado, comparar = (a, b) => a === b) => {
  if (!Array.isArray(valor) || !Array.isArray(esperado) || valor.length !== esperado.length) return false
  const restantes = [...esperado]
  return valor.every((item) => {
    const indice = restantes.findIndex((outro) => comparar(item, outro))
    if (indice === -1) return false
    restantes.splice(indice, 1)
    return true
  })
}

module.exports = { ehObjeto, possuiCampos, estaVazio, incluiValores, mesmosMembros }
