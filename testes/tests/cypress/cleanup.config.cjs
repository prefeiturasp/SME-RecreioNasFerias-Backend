const { defineConfig } = require('cypress')
const createBundler = require('@bahmutov/cypress-esbuild-preprocessor')

module.exports = defineConfig({
  video: false,
  screenshotOnRunFailure: false,
  env: { api_base_url: 'https://qa-recreionasferias.sme.prefeitura.sp.gov.br' },
  e2e: {
    supportFile: false,
    specPattern: 'tests/cypress/*.cy.js',
    setupNodeEvents(on) {
      let registrados = 0
      on('file:preprocessor', createBundler())
      on('task', {
        registrarDadosAutomacao({ registros }) { registrados += registros.length; return null },
        quantidadeRegistrada() { return registrados },
      })
    },
  },
})
