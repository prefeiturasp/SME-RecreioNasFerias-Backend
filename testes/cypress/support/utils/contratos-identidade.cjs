const { ehObjeto, possuiCampos } = require('./contratos.cjs')
const uuidRegex = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i

const diagnosticarUsuarios = (body) => {
  const validacoes = []
  const registrar = (regra, valido) => validacoes.push({ regra, valido })
  registrar('Paginacao: campos obrigatorios', possuiCampos(body, ['count', 'next', 'previous', 'results']))
  if (!ehObjeto(body)) return validacoes
  registrar('Paginacao: count numerico nao negativo', typeof body.count === 'number' && body.count >= 0)
  registrar('Paginacao: results deve ser array', Array.isArray(body.results))
  if (!Array.isArray(body.results)) return validacoes
  registrar('Paginacao: limite de um usuario', body.results.length <= 1)
  body.results.forEach((usuario, indice) => {
    const rotulo = `Usuario ${indice}`
    registrar(`${rotulo}: campos obrigatorios`, possuiCampos(usuario, ['uuid', 'rf', 'nome_completo', 'email', 'cpf', 'unidade_lotacao', 'cargo', 'perfis']))
    if (!ehObjeto(usuario)) return
    registrar(`${rotulo}: UUID valido`, typeof usuario.uuid === 'string' && uuidRegex.test(usuario.uuid))
    registrar(`${rotulo}: RF nulo ou string`, usuario.rf === null || typeof usuario.rf === 'string')
    for (const campo of ['nome_completo', 'email', 'cpf', 'unidade_lotacao']) registrar(`${rotulo}: ${campo} deve ser string`, typeof usuario[campo] === 'string')
    registrar(`${rotulo}: cargo nulo ou objeto`, usuario.cargo === null || ehObjeto(usuario.cargo))
    registrar(`${rotulo}: perfis deve ser array`, Array.isArray(usuario.perfis))
    if (!Array.isArray(usuario.perfis)) return
    usuario.perfis.forEach((perfil, posicao) => registrar(`${rotulo}: perfil ${posicao} deve conter strings`, ehObjeto(perfil) && Object.values(perfil).every((valor) => typeof valor === 'string')))
  })
  return validacoes
}

const diagnosticarPerfis = (body) => {
  const validacoes = [{ regra: 'Perfis: lista deve ser array', valido: Array.isArray(body) }]
  if (!Array.isArray(body)) return validacoes
  body.forEach((perfil, indice) => {
    const rotulo = `Perfil ${indice}`
    validacoes.push({ regra: `${rotulo}: campos obrigatorios`, valido: possuiCampos(perfil, ['id', 'codigo', 'nome', 'descricao', 'permissoes']) })
    if (!ehObjeto(perfil)) return
    for (const campo of ['codigo', 'nome', 'descricao']) validacoes.push({ regra: `${rotulo}: ${campo} deve ser string`, valido: typeof perfil[campo] === 'string' })
    validacoes.push({ regra: `${rotulo}: id nulo ou inteiro`, valido: perfil.id === null || Number.isInteger(perfil.id) })
    validacoes.push({ regra: `${rotulo}: permissoes deve ser array`, valido: Array.isArray(perfil.permissoes) })
    if (!Array.isArray(perfil.permissoes)) return
    perfil.permissoes.forEach((permissao, posicao) => {
      const campos = ['codigo', 'recurso', 'nome_recurso', 'acao']
      validacoes.push({ regra: `${rotulo}: permissao ${posicao} deve respeitar o contrato`, valido: possuiCampos(permissao, campos) && campos.every((campo) => typeof permissao[campo] === 'string') })
    })
  })
  return validacoes
}

module.exports = { diagnosticarUsuarios, diagnosticarPerfis }
