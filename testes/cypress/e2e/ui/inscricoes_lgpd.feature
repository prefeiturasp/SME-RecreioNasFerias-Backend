# language: pt
@ui @inscricoes_lgpd
Funcionalidade: Consentimento LGPD na interface de inscricoes
  Como um usuario autorizado
  Quero confirmar a declaracao de tratamento de dados pessoais
  Para salvar a inscricao com consentimento explicito

  Esquema do Cenario: Bloquear <acao> sem aceitar a declaracao
    Dado que abri o cadastro de participante com API simulada para "<acao>"
    Quando solicito "<acao>" na interface
    E confirmo o envio sem marcar o checkbox da declaracao
    Entao a interface deve exigir o aceite e nao enviar a inscricao

    Exemplos:
      | acao                |
      | Salvar Rascunho     |
      | Finalizar Inscricao |

  Esquema do Cenario: Confirmar <acao> com aceite da declaracao
    Dado que abri o cadastro de participante com API simulada para "<acao>"
    Quando solicito "<acao>" na interface
    E marco o checkbox e confirmo a declaracao
    Entao a interface deve enviar o aceite e apresentar o status "<status>"

    Exemplos:
      | acao                | status   |
      | Salvar Rascunho     | RASCUNHO |
      | Finalizar Inscricao | COMPLETA |

  Esquema do Cenario: Cancelar a declaracao ao solicitar <acao>
    Dado que abri o cadastro de participante com API simulada para "<acao>"
    Quando solicito "<acao>" na interface
    E cancelo a declaracao de dados pessoais
    Entao devo permanecer no formulario sem enviar a inscricao

    Exemplos:
      | acao                |
      | Salvar Rascunho     |
      | Finalizar Inscricao |

  Esquema do Cenario: Exigir novo aceite ao reabrir o termo de <acao>
    Dado que abri o cadastro de participante com API simulada para "<acao>"
    Quando solicito "<acao>" na interface
    E marco o checkbox e cancelo a declaracao
    E solicito "<acao>" na interface
    Entao o checkbox da declaracao deve estar desmarcado

    Exemplos:
      | acao                |
      | Salvar Rascunho     |
      | Finalizar Inscricao |
