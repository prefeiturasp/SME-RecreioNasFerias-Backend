const { expectSeguro } = require('../../cypress/support/utils/assertions.cjs')
const { diagnosticarUsuarios } = require('../../cypress/support/utils/contratos-identidade.cjs')

describe('Privacidade das assercoes', () => {
  it('mensagens, valores e diferencas de falha nao contem dados pessoais', () => {
    const segredo = 'DADO_FICTICIO_PRIVADO'
    const diagnostico = diagnosticarUsuarios({ count: 1, next: null, previous: null, results: [{ cpf: segredo }] })
    for (const { regra, valido } of diagnostico) {
      if (valido) { expectSeguro(valido, regra).to.be.true; continue }
      let falha
      try { expectSeguro(valido, regra).to.be.true } catch (erro) { falha = erro }
      expect(Boolean(falha), 'Contrato invalido deve falhar').to.be.true
      expect(!JSON.stringify(falha).includes(segredo), 'Erro sem dado pessoal').to.be.true
      expect(!falha.stack.includes(segredo), 'Stack sem dado pessoal').to.be.true
      expect(typeof falha.actual === 'boolean', 'Actual booleano').to.be.true
      expect(falha.expected === undefined || falha.expected === true || falha.expected === 'true', 'Expected sem dados da API').to.be.true
    }
  })
})
