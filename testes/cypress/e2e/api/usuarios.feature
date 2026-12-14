# language: pt
@usuarios
Funcionalidade: Usuarios
  Como um usuario autorizado
  Quero consultar servidores e validar os dados de cadastro
  Para gerenciar o acesso ao sistema

  Cenario: Listar usuarios com autenticacao
    Dado que autentiquei para consultar usuarios
    Quando consulto a lista de usuarios
    Entao a resposta de usuarios deve retornar 200
    E a lista de usuarios deve respeitar o contrato

  Cenario: Consultar servidor sem informar RF
    Dado que autentiquei para consultar usuarios
    Quando consulto um servidor sem RF
    Entao a resposta de usuarios deve retornar 400
    E a resposta de usuarios deve informar um erro

  Esquema do Cenario: Recusar cadastro com <regra>
    Dado que autentiquei para consultar usuarios
    Quando envio cadastro de usuario com "<regra>"
    Entao a resposta de usuarios deve retornar 400
    E a resposta de usuarios deve informar um erro

    Exemplos:
      | regra           |
      | campos ausentes |
      | RF ausente      |
      | perfil ausente  |
      | perfil invalido |
      | RF longo        |

  Esquema do Cenario: Recusar <metodo> em <rota> com token <token>
    Quando acesso usuarios com "<metodo>" em "<rota>" com token "<token>"
    Entao a resposta de usuarios deve retornar 401

    Exemplos:
      | metodo | rota     | token    |
      | GET    | lista    | ausente  |
      | POST   | lista    | ausente  |
      | GET    | cargos   | ausente  |
      | GET    | consulta | ausente  |
      | GET    | lista    | invalido |
      | POST   | lista    | invalido |
      | GET    | cargos   | invalido |
      | GET    | consulta | invalido |
