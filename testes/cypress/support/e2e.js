require('@shelex/cypress-allure-plugin')
require('./utils/cleanup.cjs')
import './commands_api'
import './commands_ui'

Cypress.on('uncaught:exception', () => false)
