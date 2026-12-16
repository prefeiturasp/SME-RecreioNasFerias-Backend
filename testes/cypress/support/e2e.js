require('@shelex/cypress-allure-plugin')
require('./utils/cleanup.cjs')
import './commands_api'
import './commands_ui'
const { limparSessao } = require('./utils/sessao.cjs')
const { limparDadosOperacionais } = require('./utils/dados-operacionais.cjs')

after(() => { limparSessao(); limparDadosOperacionais() })

Cypress.on('uncaught:exception', () => false)
