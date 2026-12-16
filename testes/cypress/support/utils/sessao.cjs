let tokenAcesso
let tokenRenovado
const definirToken = (token) => { tokenAcesso = token }
const obterToken = () => tokenAcesso
const definirTokenRenovado = (token) => { tokenRenovado = token }
const obterTokenRenovado = () => tokenRenovado
const limparSessao = () => { tokenAcesso = undefined; tokenRenovado = undefined }
module.exports = { definirToken, obterToken, definirTokenRenovado, obterTokenRenovado, limparSessao }
