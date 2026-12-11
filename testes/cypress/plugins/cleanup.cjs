const { recursos, uuidValido } = require('../support/utils/cleanup-records.cjs')

const criarLimpeza = (config, fetchApi = fetch) => {
  const pendentes = new Map()
  const base = config.env.api_base_url.replace(/\/$/, '')
  const ausentes = {
    inscricoes: 'Inscrição não encontrada.',
    'definicoes-polos': 'Definição de Polo não encontrada.',
  }
  let authorizationAtual

  const registrar = ({ registros, authorization }) => {
    if (new URL(base).hostname !== 'qa-recreionasferias.sme.prefeitura.sp.gov.br') throw new Error('Limpeza de automacao disponivel somente em QA')
    if (typeof authorization !== 'string' || !authorization.startsWith('Bearer ')) throw new Error('Credencial ausente para limpeza da automacao')
    for (const registro of registros) {
      if (!recursos.includes(registro.recurso) || !uuidValido(registro.uuid)) throw new Error('Registro invalido para limpeza da automacao')
      pendentes.set(`${registro.recurso}/${registro.uuid}`, registro)
    }
    authorizationAtual = authorization
    return null
  }

  const requisitar = (path, options) => fetchApi(`${base}${path}`, {
    ...options, redirect: 'error', signal: AbortSignal.timeout(15000),
  })

  const renovar = async () => {
    if (!config.env.api_usuario || !config.env.api_senha) return false
    const response = await requisitar('/api/v1/auth/login/', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ login: config.env.api_usuario, senha: config.env.api_senha }),
    })
    if (response.status !== 200) return false
    const body = await response.json()
    if (typeof body.token !== 'string' || !body.token) return false
    authorizationAtual = `Bearer ${body.token}`
    return true
  }

  const limpar = async () => {
    const itens = [...pendentes.entries()].reverse().sort(([, a], [, b]) => recursos.indexOf(a.recurso) - recursos.indexOf(b.recurso))
    const falhas = []
    for (const [chave, registro] of itens) {
      try {
        const excluir = () => requisitar(`/api/v1/${registro.recurso}/${registro.uuid}/`, {
          method: 'DELETE', headers: { Authorization: authorizationAtual },
        })
        let response = await excluir()
        if (response.status === 401 && await renovar()) response = await excluir()
        let ausente = false
        if (response.status === 400 && ausentes[registro.recurso]) {
          const body = await response.json()
          ausente = body.detalhe === ausentes[registro.recurso]
        }
        if ([204, 404].includes(response.status) || ausente) pendentes.delete(chave)
        else falhas.push(`${registro.recurso}: HTTP ${response.status}`)
      } catch {
        falhas.push(`${registro.recurso}: falha na requisicao de limpeza`)
      }
    }
    return { pendentes: pendentes.size, falhas }
  }

  return { registrar, limpar }
}

const instalarLimpeza = (on, config, fetchApi = fetch) => {
  const limpeza = criarLimpeza(config, fetchApi)
  const handlers = { 'after:spec': [], 'after:run': [] }
  on('task', { registrarDadosAutomacao: limpeza.registrar })
  const registrarEvento = (evento, handler) => {
    if (Object.hasOwn(handlers, evento)) handlers[evento].push(handler)
    else on(evento, handler)
  }
  const ativar = () => {
    for (const evento of Object.keys(handlers)) on(evento, async (...args) => {
      let erroPlugin
      for (const handler of handlers[evento]) {
        try { await handler(...args) } catch (erro) { erroPlugin ||= erro }
      }
      const resultado = await limpeza.limpar()
      if (resultado.pendentes) {
        const mensagem = `Limpeza da automacao: ${resultado.pendentes} registro(s) pendente(s). ${resultado.falhas.join('; ')}`
        if (evento === 'after:run' || !config.isTextTerminal) throw new Error(mensagem)
        console.error(mensagem)
      }
      if (erroPlugin) throw erroPlugin
    })
  }
  return { on: registrarEvento, ativar }
}

module.exports = { criarLimpeza, instalarLimpeza }
