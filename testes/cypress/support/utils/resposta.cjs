const resumirResposta = ({ status, body, headers }) => ({
  status,
  body: body && typeof body === 'object' && Object.hasOwn(body, 'token') ? { token: body.token } : body,
  headers: { 'content-type': headers?.['content-type'], allow: headers?.allow },
})

module.exports = { resumirResposta }
