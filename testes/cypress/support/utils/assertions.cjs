const proteger = (operacao, mensagem) => {
  try {
    return operacao()
  } catch (erro) {
    if (erro?.name !== 'AssertionError') throw erro
    throw new Error(mensagem)
  }
}

const expectSeguro = (valor, mensagem = 'Validacao da resposta da API') => {
  const envolver = (assertion, contexto) => new Proxy(assertion, {
    get(target, propriedade) {
      const resultado = proteger(() => Reflect.get(target, propriedade), mensagem)
      if (typeof resultado === 'function') return envolver(resultado, target)
      return resultado instanceof chai.Assertion ? envolver(resultado) : resultado
    },
    apply(target, thisArg, args) {
      const proximo = proteger(() => Reflect.apply(target, contexto || thisArg, args), mensagem)
      return proximo instanceof chai.Assertion ? envolver(proximo) : proximo
    },
  })
  return envolver(chai.expect(valor))
}


const validarSeguro = (valor, cadeia, ...args) => {
  const partes = cadeia.split('.')
  let assertion = expectSeguro(valor, `Validacao da API: ${cadeia}`)
  for (const parte of partes.slice(0, -1)) assertion = assertion[parte]
  const ultima = assertion[partes[partes.length - 1]]
  if (typeof ultima === 'function') ultima(...args)
}

module.exports = { expectSeguro, validarSeguro }
