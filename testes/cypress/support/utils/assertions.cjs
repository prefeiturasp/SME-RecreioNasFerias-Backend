const expectSeguro = (condicao, mensagem = 'Validacao da resposta da API') => {
  if (typeof condicao !== 'boolean') throw new Error('Assercao segura requer uma condicao booleana')
  return chai.expect(condicao, mensagem)
}

module.exports = { expectSeguro }
