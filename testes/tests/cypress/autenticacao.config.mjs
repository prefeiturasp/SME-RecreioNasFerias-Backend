import config from '../../cypress.config.js'
config.e2e.baseUrl = null
config.e2e.supportFile = 'tests/cypress/autenticacao.support.js'
config.e2e.env.api_usuario = 'usuario-ficticio'
config.e2e.env.api_senha = 'senha-ficticia'
config.e2e.retries = 0
export default config
