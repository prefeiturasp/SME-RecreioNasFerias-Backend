const { expectSeguro } = require('../../cypress/support/utils/assertions.cjs')
const { diagnosticarUsuarios } = require('../../cypress/support/utils/contratos-identidade.cjs')
const { preservarResposta, processarResposta, protegerDados } = require('../../cypress/support/utils/dados-operacionais.cjs')
const { resumirResposta } = require('../../cypress/support/utils/resposta.cjs')

describe('Privacidade das assercoes', () => {
  it('iteracoes recebem dados privados sem incluir credenciais no subject publico', () => {
    const segredo = 'CREDENCIAL_FICTICIA_DE_LISTA'
    let visitados = 0
    cy.wrap(protegerDados([{ token: segredo }, { token: segredo }]), { log: false }).as('listaPrivada')
      .each(processarResposta((item) => {
        expect(item.token === segredo, 'Item privado disponivel').to.be.true
        visitados++
      }))
    cy.get('@listaPrivada', { log: false }).then((publico) => {
      expect(!JSON.stringify(publico).includes(segredo), 'Lista publica sem credenciais').to.be.true
      expect(visitados === 2, 'Todos os itens processados').to.be.true
    })
  })
  it('aliases de respostas e retornos de callbacks nao carregam credenciais', () => {
    const segredo = 'CREDENCIAL_FICTICIA_NAO_EXIBIR'
    cy.then({ log: false }, () => preservarResposta({ status: 200, body: { token: segredo, refresh: segredo, cpf: segredo } })).as('respostaPrivada')
    cy.get('@respostaPrivada', { log: false }).then((publico) => {
      expect(!JSON.stringify(publico).includes(segredo), 'Alias sem credencial').to.be.true
    })
    cy.get('@respostaPrivada', { log: false }).then(processarResposta((privado) => {
      expect(privado.body.token === segredo, 'Token disponivel somente na operacao privada').to.be.true
      return privado.body
    })).as('bodyPrivado')
    cy.get('@bodyPrivado', { log: false }).then((publico) => {
      expect(!JSON.stringify(publico).includes(segredo), 'Retorno do callback sem credencial').to.be.true
    })
    cy.get('@bodyPrivado', { log: false }).then(processarResposta((privado) => privado.token)).as('valorPrivado')
    cy.get('@valorPrivado', { log: false }).then((publico) => {
      expect(!JSON.stringify(publico).includes(segredo), 'Retorno primitivo protegido').to.be.true
    })
    const resumo = resumirResposta({ status: 200, body: { access: segredo, refresh_token: segredo, dados: { cpf: segredo } } })
    expect(!JSON.stringify(resumo).includes(segredo), 'Fallback sem dados arbitrarios').to.be.true
  })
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
