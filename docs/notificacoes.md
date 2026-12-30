# Notificações por e-mail (frente 4)

Código em `backend/src/continuo/notificacoes.py`. Testes em `backend/tests/test_notificacoes.py`.

## Privacidade obrigatória

O assunto e o corpo do e-mail **nunca** citam medicamento, princípio ativo, dosagem, SKU, laboratório, motivo, justificativa ou valor. Mesmo que o evento recebido contenha esses campos, eles são ignorados e o e-mail apenas direciona o paciente para ver os detalhes após o login.

- O código do pedido (aceito como `codigo` — formato `PED-XXXXXXXX` vindo de `Compras` — ou `codigoPedido`) só é incluído quando segue `^[A-Za-z0-9_-]{3,40}$` e apenas nos tipos `COMPRA_CONFIRMADA`, `ENTREGUE` e `PENDENCIA`.
- Nenhum dado de saúde é gravado em logs.

## Contrato para as frentes 1 e 2

Invocação assíncrona (`InvocationType="Event"`) da Lambda `continuo.notificacoes.handler`.

Como `Mandatos`, `Compras` e `Excecoes` guardam `userId` (claim `sub` do Cognito) e não o e-mail, a Lambda aceita **`userId`** (resolvido via Cognito quando `USER_POOL_ID` está configurado) ou **`destinatario`** direto:

```json
{
  "tipo": "COMPRA_CONFIRMADA",
  "userId": "<sub-do-cognito>",
  "codigo": "PED-A1B2C3D4"
}
```

*(Ou com `"destinatario": "paciente@exemplo.com"` no lugar de `userId`.)*

### Tipos aceitos (rotas conferidas em `frontend/src/App.tsx`)

| `tipo` | Sinônimo aceito | Rota no link | Inclui código? | Quando enviar |
|---|---|---|---|---|
| `COMPRA_CONFIRMADA` | — | `/paciente/historico` | Sim | Compra confirmada pela farmácia (`servico.py`). |
| `ENTREGUE` | — | `/paciente/historico` | Sim | Entrega fictícia registrada (`reconciliacao.py`). |
| `APROVACAO` | `APROVACAO_NECESSARIA` | `/paciente/decisao` | Não | Exceção `APROVACAO` aberta acima do limite. |
| `NOVO_MANDATO` | — | `/paciente/autorizacao/nova` | Não | Exceção `NOVO_MANDATO` (limite total ou usos atingido). |
| `DECISAO` | `SEM_COMPRA` | `/paciente` | Não | Exceção `DECISAO` ou ciclo encerrado sem compra. |
| `ESTOQUE_BAIXO` | — | `/paciente` | Não | Alerta de estoque próximo ao fim. |
| `PENDENCIA` | `PAGO_SEM_PEDIDO` | `/paciente/historico` | Sim | Pago na rede, mas pedido recusado pela farmácia. |

### Variáveis de ambiente e permissões (para `infra/`)

| Variável | Obrigatória | Descrição |
|---|---|---|
| `REMETENTE_SES` | Sim | Endereço verificado no Amazon SES. |
| `URL_APP` | Não | URL base do frontend no Amplify (padrão `https://continuo.local`). |
| `USER_POOL_ID` | Para usar `userId` | ID do User Pool do Cognito (`LoginUsuariosId`). |

- Permissões IAM necessárias na Lambda de notificações:
  - `ses:SendEmail` no remetente verificado;
  - `cognito-idp:ListUsers` no User Pool (quando usar `userId`).
- Em modo sandbox do SES, o destinatário também precisa estar verificado.
- Erros do SES não são engolidos, para que o retry assíncrono/DLQ da Lambda funcione.
