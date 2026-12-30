# Regras, mandatos fechados e pagamento (frente 2)

Código em `backend/src/continuo/compras`. Infraestrutura em `infra/lib/compras.ts`.

## Fluxo de uma compra

1. Confere os documentos assinados, a farmácia, o produto, a oferta e os limites.
2. Reserva o saldo em uma transação do DynamoDB.
3. Cria o pedido na farmácia e compara o total com a oferta.
4. Assina o checkout, fecha os mandatos do AP2 e verifica a cadeia com o SDK.
5. Grava `PAGAMENTO_PENDENTE`, envia a transferência à testnet e espera a confirmação.
6. Avisa a farmácia, emite os recibos e conclui.

```mermaid
stateDiagram-v2
  [*] --> RESERVADA: regras e reserva
  RESERVADA --> PAGAMENTO_PENDENTE: mandatos verificados
  RESERVADA --> LIBERADA: falha antes do envio
  PAGAMENTO_PENDENTE --> CONFIRMADA: pago e reconhecido pela farmácia
  PAGAMENTO_PENDENTE --> PAGAMENTO_INCERTO: rede ou farmácia sem resposta
  PAGAMENTO_INCERTO --> CONFIRMADA: Reconciliador recupera o comprovante
  PAGAMENTO_INCERTO --> LIBERADA: autorização venceu sem uso
  PAGAMENTO_INCERTO --> PENDENCIA: pago, mas a farmácia recusou
  PENDENCIA --> CONFIRMADA: a farmácia reconheceu depois
  LIBERADA --> RESERVADA: nova tentativa, mesmo nonce
```

| Arquivo | Conteúdo |
|---|---|
| `regras.py` | Verificações puras: vigência, equivalência, oferta, limites e intervalo. |
| `ap2.py` | Mandatos, recibos e a ligação do SDK com o KMS. |
| `pagamento.py`, `evm.py` | Transferência de USDC assinada no KMS. |
| `servico.py` | As cinco operações do agente, a aprovação e o dossiê de contestação. |
| `repositorio.py` | Reserva atômica, estados e trava da carteira. |
| `reconciliacao.py` | Rotina de um em um minuto: compras incertas, entregas e novas consultas. Nunca paga. |

## Para a frente 1: tabelas, chaves e mandatos

| Tabela | Partição | Ordenação |
|---|---|---|
| Mandatos | `mandateId` | |
| Produtos | `sku` | |
| Farmacias | `farmaciaId` | |
| Estoques | `mandateId` | |
| Compras | `mandateId` | `ciclo` |
| Excecoes | `excecaoId` | |
| Eventos | `taskId` | `ordem` |

Todas as chaves de tabela são texto. No KMS, são quatro chaves `SIGN_VERIFY`: `plataforma`, `agente` e `farmacia` em `ECC_NIST_P256`, e `carteira` em `ECC_SECG_P256K1`.

**Ligação ao stack**, já feita em `infra/lib/continuo-stack.ts`:

```ts
const compras = new Compras(this, "Compras", { tabelas, chaves });
const frente3 = new AgenteEFarmacias(this, "Frente3", {
  codigo,
  compras: compras.servico,
  reconciliador: compras.reconciliador,
});
if (frente3.iniciador) compras.retomarCom(frente3.iniciador);
```

O construct exige o pacote gerado por `python scripts/empacotar_compras.py`. Rode esse comando antes de `npm test`, `cdk synth` ou `cdk deploy`. O CI já faz isso.

**Criar um mandato**, depois do consentimento com MFA:

```python
from continuo.compras.ap2 import ChaveKms, emitir_mandatos_abertos

documentos = emitir_mandatos_abertos(regras, limites, ChaveKms(kms, ID_PLATAFORMA), ChaveKms(kms, ID_AGENTE), inicio, fim)
tabela.put_item(Item={"mandateId": mandate_id, "situacao": "ATIVO", **documentos})
```

- Os campos de `regras` e `limites` estão na documentação da função. Há um exemplo completo em `backend/tests/ambiente.py`.
- O Serviço de Mandatos precisa de `kms:Sign` e `kms:GetPublicKey` na chave `plataforma`, e só de `kms:GetPublicKey` na chave `agente`.
- Revogar é um `UpdateItem` que muda `situacao` para `REVOGADO`. **Não regravar o item inteiro**: ele guarda `totalGastoCentavos`, `quantidadeCompras` e `ultimaCompraEm`.

**Aprovar uma exceção** do tipo `APROVACAO`, depois do MFA:

1. Mostrar `farmacia`, `titulo` e `valorCentavos` do item em `Excecoes`.
2. Gravar no item o resultado de `aprovar_excecao(excecao, chave_plataforma, inicio, fim)`, com `situacao: "APROVADA"`. Usar validade curta, como 10 minutos.
3. Chamar o Serviço de Compras com `{"operacao": "executar_aprovacao", "argumentos": {"excecaoId": "..."}}`.

**Avisar que o mandato acabou.** Uma exceção do tipo `NOVO_MANDATO` indica que o saldo ou o número de compras se esgotou. Ela não pode ser aprovada: mostrar o `motivo` e oferecer a criação de um novo mandato.

**Cadastros.** `scripts/popular_dados.py` preenche `Produtos` e `Farmacias`. O item em `Estoques` é criado junto com o mandato, com o que o paciente informar:

```json
{ "sku": "losartana-50mg-30cp-lab-a", "titulo": "Losartana 50 mg", "laboratorio": "Laboratório A",
  "principioAtivo": "losartana potassica", "dosagemMg": 50, "forma": "comprimido", "quantidade": 30,
  "generico": true, "retencaoReceita": false }
{ "farmaciaId": "farmacia-alfa", "nome": "Farmácia Alfa", "urlBase": "https://...", "enderecoRecebimento": "0x..." }
{ "mandateId": "...", "comprimidos": 12, "consumoDiario": 1, "medidoEm": "2027-01-04T12:00:00Z" }
```

## Para a frente 3: agente e farmácias

- O contrato de `contratos.py` foi seguido sem mudanças. `opcaoId` tem o formato `farmacia|sku`.
- `aguardar` grava a data em `Mandatos`, e o Reconciliador chama o iniciador nesse dia, com o mesmo ciclo.
- `listar_opcoes` acrescenta um `aviso` quando todas as opções subiram mais de 15% e ainda há pelo menos 2 dias de folga. É uma informação para o agente, e não um bloqueio.
- O servidor MCP espera até 22 segundos por uma compra. Se a resposta não chegar, o agente consulta de novo e recebe o estado atual, sem iniciar outra.
- Em `agente-e-farmacias.ts`, a propriedade `reconciliador` dá a ele acesso às rotas de pedido.

## Para a frente 4: telas

Chamar com `{"operacao": "consultar_compra", "argumentos": {"userId", "mandateId", "ciclo"}}`. O `userId` vem do token do Cognito. A resposta traz `autorizado`, `decisao`, `pago` (com link do explorador), `entregue` e `eventos`.

O resumo da compra e a exceção do tipo `APROVACAO` trazem `titulo`, `quantidade`, `precoCentavos`, `freteCentavos` e `valorCentavos`, que é a soma dos dois. A exceção traz também `limitePorCompraCentavos` e `prazoEntregaDias`.

- `PAGAMENTO_INCERTO`: "Estamos confirmando o pagamento". Não oferecer novo pagamento.
- `PENDENCIA`: o dinheiro saiu, e a farmácia recusou. Precisa de atendimento, que ainda não tem tela nem responsável.

## Decisões

- **Regras próprias também assinadas.** Dosagem e intervalo não cabem no AP2. Sem assinatura, bastaria alterar a tabela para mudar o remédio.
- **A aprovação afrouxa só o limite por compra.** As outras regras continuam valendo, e a compra conta nos totais do mandato.
- **O SDK confere as restrições, e o backend confere o vínculo.** O SDK não compara o total do checkout com o do pagamento. Nós comparamos.
- **Log do SDK desligado.** Ele grava os mandatos em arquivo, e eles contêm dados de saúde.
- **Trava da carteira.** Uma transação por vez, com vencimento de 60 segundos caso a Lambda caia.
- **Reserva com leitura conferida.** A transação só grava se os documentos e contadores ainda forem os que foram avaliados.

## Limitações

- Os testes usam um nó simulado. A primeira transação real depende do deploy.
- O SDK tolera 5 minutos de diferença de relógio na validade dos mandatos fechados.
- O catálogo e as compras em aberto são lidos com `Scan`, adequado só ao volume do MVP.

## Primeira transação na testnet

Não depende do agente, da API nem do site. Exige o deploy da `main` atual e acesso à conta AWS (`aws configure`). Na raiz do projeto, com os pacotes de `backend/requirements-dev.txt` instalados:

1. **Cadastrar medicamentos e farmácias:**
   ```bash
   python scripts/popular_dados.py
   ```
2. **Ver o endereço e o saldo da carteira:**
   ```bash
   python scripts/testar_compra.py carteira
   ```
3. **Enviar a esse endereço**, na Base Sepolia, USDC de teste, pelo [faucet da Circle](https://faucet.circle.com), e ETH de teste, para a taxa da rede.
4. **Rodar os três cenários:**
   ```bash
   python scripts/testar_compra.py concluida
   python scripts/testar_compra.py bloqueada
   python scripts/testar_compra.py confirmacao-perdida
   ```
5. **Guardar no README** a tarefa e o link da transação que o script mostra.

Cada cenário tenta comprar duas vezes, para mostrar que a repetição não paga de novo. O último espera o Reconciliador, que roda a cada minuto.

**Quem assina a autorização no teste é quem roda o script**, com a própria permissão na AWS. No produto, a assinatura só acontece depois que o paciente confirma com o segundo fator. As autorizações de teste começam com `teste-`, valem um dia e são canceladas no fim.

Permissões necessárias para quem roda:

| Serviço | Permissão |
|---|---|
| CloudFormation | `DescribeStacks` |
| DynamoDB | `PutItem` em `Produtos` e `Farmacias`; `PutItem` e `UpdateItem` em `Mandatos`; `PutItem` em `Estoques`; `GetItem` e `PutItem` em `FarmaciaAlfa` |
| KMS | `GetPublicKey` nas chaves `plataforma`, `agente` e `carteira`; `Sign` só na `plataforma` |
| Lambda | `InvokeFunction` no Serviço de Compras |

Apagar e recriar a chave da carteira muda o endereço, e o saldo de teste se perde.

## Perguntas prováveis da banca

**Como garantem que não pagam duas vezes?** Há duas barreiras. No banco, existe uma só compra por mandato e ciclo. Na rede, o nonce vem dessa mesma chave, e o contrato do USDC aceita cada nonce uma única vez.

**O que o AP2 faz aqui?** Prova o que o paciente delegou. Antes de a carteira assinar, o SDK verifica se o pagamento fechado respeita o mandato aberto: farmácia, produto, valor, orçamento e número de usos.

**E se alguém alterar o limite no banco?** A assinatura deixa de conferir, e a compra é bloqueada.

**E se a Lambda cair no meio?** O estado é gravado antes do envio. Se ela cair antes, a reserva é liberada. Se cair depois, o Reconciliador procura o pagamento na rede pelo nonce.

**E se o paciente revogar durante a compra?** O mandato é conferido na leitura, na reserva e no registro do envio. Depois disso, a compra não é desfeita.

**E se o cliente contestar?** `consultar_compra` reúne mandatos, justificativa, transação, recibos assinados e eventos em ordem.

## Evidência por cenário

| Cenário | Teste |
|---|---|
| Transação concluída | `test_pagamento.py::test_transacao_concluida` |
| Operação bloqueada | `test_excecao.py::test_pedir_para_passar_do_limite_nao_paga` |
| Confirmação perdida | `test_reconciliacao.py::test_confirmacao_perdida` |
