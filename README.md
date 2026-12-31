# Contínuo: reposição automática de medicamentos de uso contínuo

> Projeto final de Agentic Payments · **Foco Buyer** · compra sem o usuário presente (*Human Not Present*)

O plano de saúde oferece o Contínuo como benefício aos seus pacientes crônicos. O paciente autoriza uma vez, com limites claros, a recompra da sua medicação. Antes de o remédio acabar, um agente compara as ofertas das farmácias, decide se compra, espera ou pede aprovação, e paga dentro do que foi autorizado.

**Frontend:** `https://main.<appId>.amplifyapp.com` *(preencher após o deploy)*

> **Situação atual:** este documento descreve o planejado. Hoje estão prontos no código as farmácias, o servidor MCP e o Agente Comprador (frente 3) e o Serviço de Compras com o Reconciliador (frente 2), testados em conjunto com a rede simulada. As tabelas, as chaves e o login (frente 1) já estão no CDK. Nada foi publicado na AWS. Os itens marcados com *(preencher)* dependem de resultados que ainda não existem.

## Sumário

1. [Problema, cliente e proposta](#1-problema-cliente-e-proposta)
2. [Arquitetura](#2-arquitetura)
3. [Protocolo e pagamento](#3-protocolo-e-pagamento)
4. [Modelo de confiança](#4-modelo-de-confiança)
5. [Registros de decisão](#5-registros-de-decisão)
6. [Cenários e casos de falha](#6-cenários-e-casos-de-falha)
7. [KPI e viabilidade](#7-kpi-e-viabilidade)
8. [Deploy](#8-deploy)
9. [Testes](#9-testes)
10. [Limitações e próximos passos](#10-limitações-e-próximos-passos)
11. [Equipe](#11-equipe)

---

## 1. Problema, cliente e proposta

### O problema

Quem toma remédio todos os dias precisa lembrar de recomprá-lo. Quando esquece, pode interromper o tratamento. Quando lembra em cima da hora, compra onde der, pelo preço que estiver.

Um estudo de 2016 estimou em [30,8%](https://revistas.usp.br/rsp/es/article/view/126589) a prevalência de baixa adesão ao tratamento de doenças crônicas no Brasil. O esquecimento da recompra é apenas uma das causas possíveis, e é nela que o Contínuo atua.

### Quem paga e quem usa

| Papel | Quem é | O que ganha |
|---|---|---|
| **Cliente** | Operadora de plano de saúde | Um benefício para pacientes crônicos e um indicador agregado de continuidade do tratamento. |
| **Usuário** | Paciente crônico, muitas vezes idoso, ou seu cuidador | Não precisa lembrar da recompra e mantém o controle do gasto. |
| **Fornecedor** | Farmácia | Recebe pedidos já pagos. |

### Modelo de receita

- A operadora paga uma **mensalidade por paciente ativo**.
- O paciente **não paga pelo aplicativo**. Ele paga o remédio, dentro do limite que autorizou.
- As farmácias **não pagam comissão**. Assim, o agente não tem incentivo para favorecer uma loja.

### Por que um agente

Um agendamento comum repete sempre o mesmo pedido. Aqui a situação muda a cada ciclo: estoque em casa, preço, prazo de entrega e falta do produto habitual. O paciente também tem preferências em linguagem natural, como "prefiro o mesmo laboratório, mas troco se a diferença for grande".

O agente pondera esses fatores e explica a decisão. A mesma preferência leva a escolhas diferentes conforme o contexto:

| Contexto | Decisão esperada |
|---|---|
| 12 dias de estoque, laboratório habitual entrega em 5 dias | **Comprar** o habitual |
| 2 dias de estoque, mesmas ofertas, outro laboratório permitido entrega amanhã | **Comprar** o que chega a tempo |
| 12 dias de estoque, preços permitidos, mas bem acima da última compra | **Esperar** e consultar de novo |
| 2 dias de estoque, todas as ofertas acima do limite | **Pedir aprovação** ao paciente |

O agente **não decide** o que é equivalente, quanto custa nem se a compra está autorizada. Isso é feito em código.

### Escopo

- Pacientes, farmácias, preços, estoque e entregas são **fictícios**.
- O pagamento acontece em **testnet**, somente com ativos de teste.
- Medicamentos com retenção de receita são **bloqueados pelo backend**.
- O sistema não recomenda tratamento nem altera dosagem.

---

## 2. Arquitetura

```mermaid
flowchart LR
  U[Paciente]
  O[Operadora]

  subgraph AWS["AWS · us-east-1"]
    FE[Frontend<br/>Amplify Hosting]
    COG[Cognito<br/>sem autocadastro + MFA]
    API[API Gateway]
    MAN[Serviço de Mandatos<br/>Lambda]
    IND[Indicadores agregados<br/>Lambda]
    SCH[EventBridge Scheduler]
    INI[Iniciador do ciclo<br/>Lambda]
    AG[Agente Comprador<br/>Strands + AgentCore]
    MCP[Servidor MCP<br/>Lambda]
    COM[Serviço de Compras<br/>Lambda]
    REC[Reconciliador<br/>Lambda]
    KMSM[KMS<br/>chave dos mandatos]
    KMSA[KMS<br/>chaves AP2 da compra]
    KMSC[KMS<br/>chave da carteira]
    DB[(DynamoDB)]
    NOT[Notificações<br/>Lambda + SES]
    FA[API Farmácia Alfa<br/>Lambda]
    FB[API Farmácia Beta<br/>Lambda]
  end

  NET[(Base Sepolia<br/>testnet)]

  U --> FE
  O --> FE
  FE --> COG
  FE --> API
  API --> MAN
  API --> COM
  API --> IND
  API -->|mensagem do paciente| INI
  IND --> DB
  MAN --> KMSM
  MAN --> DB
  MAN --> SCH
  SCH -->|mandateId e ciclo| INI
  INI --> AG
  AG -->|MCP| MCP
  MCP --> COM
  COM --> DB
  COM -->|fecha os mandatos| KMSA
  COM -->|assina o pagamento| KMSC
  COM -->|envia o pagamento| NET
  COM -->|oferta e pedido| FA
  COM -->|oferta e pedido| FB
  SCH --> REC
  REC -->|consulta o pedido| FA
  REC -->|consulta o pedido| FB
  REC -->|consulta o pagamento| NET
  REC --> DB
  COM --> NOT
  NOT --> U
```

O agente nunca acessa diretamente as farmácias, o banco, as chaves ou a testnet. Tudo passa pelo Serviço de Compras.

### Componentes

| Componente | Responsabilidade |
|---|---|
| **Frontend (Amplify Hosting)** | Telas do paciente e painel da operadora, publicados como site estático com HTTPS. |
| **Cognito** | Login sem autocadastro e com MFA. Os grupos `paciente` e `operadora` separam os acessos. |
| **API Gateway** | Entrada do backend. Valida o token do Cognito e aceita chamadas de navegador apenas do domínio do Amplify. |
| **Serviço de Mandatos** | Cria, assina e revoga os mandatos abertos, e cria ou remove o agendamento. |
| **EventBridge Scheduler** | Dispara os ciclos, as novas consultas e a reconciliação. |
| **Iniciador do ciclo** | Inicia o agente com uma sessão vinculada a um único mandato e ciclo. |
| **Agente Comprador** | Único agente. Decide entre comprar, esperar ou devolver a decisão ao paciente. |
| **Servidor MCP** | Expõe ao agente um conjunto restrito de ferramentas. |
| **Serviço de Compras** | Consulta ofertas, aplica as regras, reserva saldo, fecha os mandatos, paga e atualiza o estoque. |
| **Reconciliador** | Descobre o resultado de pagamentos sem confirmação antes de qualquer nova tentativa. |
| **APIs das farmácias** | Vendedores de referência: informam a oferta, recebem o pedido e devolvem o comprovante. |
| **Indicadores agregados** | Calcula o KPI para a operadora, sem dados individuais. |
| **Notificações** | Avisa o paciente. O e-mail não cita o remédio, que só aparece após o login. |

### API das farmácias

As farmácias são APIs comuns, sem agente e sem LLM. Elas não precisam conhecer o AP2 nem consultar a testnet.

| Rota | Acesso | O que faz |
|---|---|---|
| `GET /ofertas/{sku}` | Público | Informa disponibilidade, preço, frete e prazo. |
| `POST /pedidos` | Plataforma | Cria o pedido a partir da oferta e informa o total. |
| `POST /pedidos/{referencia}/pagamento` | Plataforma | Recebe o aviso de pagamento, confirma o pedido e devolve o comprovante. |
| `GET /pedidos/{referencia}` | Plataforma | Informa a situação do pedido e devolve o comprovante. |

Exemplo de oferta:

```json
{
  "ofertaId": "of_123",
  "sku": "losartana-50mg-30cp-lab-a",
  "disponivel": true,
  "precoCentavos": 3200,
  "freteCentavos": 800,
  "prazoEntregaDias": 2,
  "validaAte": "2027-01-04T12:15:00Z"
}
```

A `referencia` é única por mandato e ciclo: repeti-la devolve o mesmo pedido. O aviso de pagamento informa a oferta e a transação, e é recusado se a oferta não for a do pedido. A farmácia recebe apenas os dados necessários para a entrega fictícia.

A farmácia **confia no aviso da plataforma**, sem conferir a testnet. Por isso, as rotas de pedido só aceitam chamadas assinadas com IAM pelo Serviço de Compras.

| Situação do pedido | Significado |
|---|---|
| `AGUARDANDO_PAGAMENTO` | Criado, ainda sem aviso de pagamento. Pode trocar de oferta. |
| `CONFIRMADO` | Pago, com código, previsão de entrega e transação. Não muda mais. |

Uma resposta fora do formato, ou a falta de resposta, é tratada como indisponível.

### Ferramentas MCP do agente

| Ferramenta | Argumentos | O que faz |
|---|---|---|
| `consultar_contexto` | nenhum | Devolve dias de estoque, última compra e preferência do paciente. |
| `listar_opcoes` | nenhum | Devolve as ofertas permitidas pelo mandato, com preço e prazo apenas para leitura. |
| `propor_compra` | `opcaoId`, `justificativa` | Pede ao backend que valide e execute a compra. |
| `aguardar` | `dias`, `motivo` | Agenda nova consulta. O backend recusa se o estoque puder acabar antes da entrega. |
| `devolver_ao_usuario` | `motivo` | Não compra e cria uma exceção para o paciente decidir. |

O mandato e o ciclo vêm da sessão, e não de argumentos do modelo. Nenhuma ferramenta recebe preço, valor, destinatário ou carteira.

### Estrutura do repositório

| Pasta | Conteúdo |
|---|---|
| `backend/` | Código Python das Lambdas em `src/continuo` e testes em `tests`. |
| `frontend/` | Aplicação React com Vite e TypeScript. |
| `infra/` | Infraestrutura em AWS CDK com TypeScript. |
| `scripts/` | Empacotamento do agente, avaliação das decisões e ajustes para a demo. |
| `.github/workflows/` | Integração contínua. |

### Combinados entre as frentes

O arquivo [`contratos.py`](backend/src/continuo/contratos.py) define o que uma frente espera da outra:

- **Frente 1 → 3:** chama a função do iniciador, de forma assíncrona, com `mandateId`, `ciclo` e, se houver, a `mensagem` do paciente.
- **Frente 3 → 2:** o servidor MCP chama a Lambda do Serviço de Compras com `operacao`, `sessao` e `argumentos`. No CDK, basta informá-la em `compras`, no construct `AgenteEFarmacias`, para substituir a simulada.
- **Frente 2 → 3:** usa `farmacias/cliente.py` para consultar ofertas, criar pedidos e informar pagamentos. A `referencia`, o *nonce* e a conversão para USDC vêm das funções de `contratos.py`.
- **Frente 2, na reconciliação:** `rede.py` procura na testnet um pagamento sem confirmação.
- **Frente 1 → 2:** entrega o mandato aberto assinado. A frente 2 o verifica e gera os mandatos fechados. As funções de assinatura prontas, as tabelas e as chaves estão em [`docs/regras-e-pagamento.md`](docs/regras-e-pagamento.md).

### Dados no DynamoDB

| Tabela | Conteúdo |
|---|---|
| `Mandatos` | Mandatos abertos assinados, regras próprias do Contínuo, situação, total gasto e quantidade de compras. |
| `Produtos` | Características usadas para verificar a equivalência. |
| `Farmacias` | Lojas autorizadas e o endereço de recebimento de cada uma. |
| `Estoques` | Quantidade estimada em casa e consumo diário informado pelo paciente. |
| `Compras` | Uma compra por mandato e ciclo, com situação, mandatos fechados, recibos, transação e comprovante. |
| `Excecoes` | Decisões pendentes do paciente. |
| `Eventos` | Histórico de cada tarefa, usado na auditoria. |
| `Sessoes` | Liga um token temporário do agente a um único mandato e ciclo. |
| `FarmaciaAlfa` e `FarmaciaBeta` | Ofertas e pedidos de cada farmácia de referência. |

---

## 3. Protocolo e pagamento

| Protocolo | Usamos? | Justificativa |
|---|---|---|
| **AP2 v0.2** | Sim, é o protocolo principal | O paciente autoriza antes e não está presente na compra. Os mandatos registram e permitem verificar o que foi delegado. |
| **MCP** | Sim, como complemento | Define o conjunto de ferramentas que o agente pode usar. |
| **UCP** | Não | Integra o agente ao checkout de lojas. Nossas farmácias de referência têm uma API própria e simples. |
| **A2A** | Não | Há apenas um agente. |

O AP2 responde **"isto foi autorizado?"**. Ele não movimenta dinheiro e aceita qualquer meio de pagamento. No MVP, o meio é uma transferência de USDC de teste.

### Papéis do AP2

A [especificação](https://github.com/google-agentic-commerce/AP2/blob/main/docs/ap2/specification.md) permite que uma entidade acumule papéis e que um papel delegue suas responsabilidades. É isso que mantém a farmácia simples:

| Papel no AP2 | Quem exerce no Contínuo |
|---|---|
| **Trusted Surface** | Tela de autorização, preenchida pelo backend e confirmada com MFA. |
| **Shopping Agent** | Agente Comprador, que escolhe, e Serviço de Compras, que fecha os mandatos em código. |
| **Merchant** | Farmácia. Ela define preço, estoque e entrega, e **delega à plataforma** a assinatura do checkout, a verificação do mandato e a emissão do recibo. |
| **Credential Provider** e **Merchant Payment Processor** | Serviço de Compras, que verifica o Payment Mandate antes de liberar o pagamento. |

Seguimos o modelo *Trusted Agent Provider*: a plataforma assina o mandato aberto somente depois do consentimento do paciente.

### Mandatos e recibos

| Documento | Quando | O que registra | Quem assina |
|---|---|---|---|
| **Checkout Mandate aberto** | Na autorização | Produtos aceitos e farmácias permitidas | Plataforma, após o consentimento |
| **Payment Mandate aberto** | Na autorização | Limite por compra, limite total, recorrência e farmácias que podem receber | Plataforma, após o consentimento |
| **Checkout** | A cada compra | Produto, farmácia e preço exatos | Plataforma, em nome da farmácia |
| **Checkout Mandate fechado** | A cada compra | Autoriza aquele checkout | Chave do agente |
| **Payment Mandate fechado** | A cada compra | Autoriza aquele pagamento | Chave do agente |
| **Recibos** | Após o resultado | Sucesso ou erro do checkout e do pagamento, com a transação | Plataforma, nos papéis delegados |

Os mandatos abertos trazem a chave pública do agente, e só ela pode fechá-los. O modelo não tem acesso a essa chave: o Serviço de Compras a usa depois de conferir todas as regras. Os mandatos usam o formato SD-JWT.

### Exemplo de Payment Mandate aberto

Conteúdo antes da assinatura:

```json
{
  "vct": "mandate.payment.open.1",
  "constraints": [
    { "type": "payment.reference", "conditional_transaction_id": "<hash do Checkout Mandate aberto>" },
    {
      "type": "payment.allowed_payees",
      "allowed": [
        { "id": "farmacia-alfa", "name": "Farmácia Alfa" },
        { "id": "farmacia-beta", "name": "Farmácia Beta" }
      ]
    },
    { "type": "payment.amount_range", "currency": "BRL", "max": 4500 },
    { "type": "payment.agent_recurrence", "frequency": "MONTHLY", "max_occurrences": 12 },
    { "type": "payment.budget", "currency": "BRL", "max": 540.00 }
  ],
  "payment_instrument": { "id": "carteira-demo", "type": "usdc-base-sepolia" },
  "cnf": { "jwk": { "kty": "EC", "crv": "P-256", "x": "...", "y": "..." } },
  "iat": 1799020800,
  "exp": 1830556800
}
```

**Atenção às unidades:** `amount_range` usa centavos, e `budget` usa reais. É assim que o SDK oficial calcula.

### O que fica fora do mandato AP2

O AP2 não tem campos para tudo de que precisamos. Estas regras ficam na tabela `Mandatos`, em um documento também assinado e vinculado ao Checkout Mandate aberto. São mostradas ao paciente na autorização e aplicadas pelo backend:

- **Equivalência:** princípio ativo, dosagem, forma, quantidade e aceitação de genérico. O Checkout Mandate recebe a lista de produtos que atendem a esses critérios na data da autorização.
- **Intervalo mínimo de 25 dias:** o SDK oficial confere o número de usos e o total gasto, mas não a frequência.
- **Preferência do paciente:** "Prefiro o mesmo laboratório, mas troco se a diferença for grande". Orienta a escolha do agente, sem ampliar nenhuma restrição.

### SDK

O SDK oficial em Python assina e verifica os mandatos. Deve ser instalado do repositório oficial, em uma versão fixa. **O pacote `ap2` do PyPI não é o oficial.**

```
ap2 @ git+https://github.com/google-agentic-commerce/AP2@e1ea56db72a6385bce3e5c1112b3a56ce60acb43
```

A dependência está em `backend/requirements-compras.txt`. A classe `ChaveKms`, em `compras/ap2.py`, liga a assinatura do SDK às chaves do KMS e serve às frentes 1 e 2.

### Pagamento em testnet

- **Rede e ativo:** USDC de teste na Base Sepolia, sem valor financeiro.
- **Conversão fixa de demonstração:** R$ 1,00 = 0,001 USDC de teste (R$ 200,00 = 0,20 USDC). Não é uma cotação. Serve para manter os valores pequenos.
- **Quem envia:** uma carteira de teste da plataforma, que representa o saldo dos pacientes no MVP. Ela também precisa de ETH de teste para a taxa da rede.
- **Quem recebe:** o endereço da farmácia, cadastrado previamente no backend.

Fluxo de uma compra:

1. O Serviço de Compras cria o pedido na farmácia e compara o total com a oferta escolhida. Qualquer diferença interrompe a compra.
2. Ele assina o checkout em nome da farmácia, fecha os dois mandatos com a chave do agente e verifica a cadeia completa.
3. Ele prepara a transferência com `transferWithAuthorization`, a função do contrato do USDC que usa um *nonce* próprio e uma validade curta, e grava a compra como `PAGAMENTO_PENDENTE` **antes** de enviar.
4. Ele assina com a carteira, envia a transação à testnet e espera a confirmação.
5. Ele avisa a farmácia, que devolve o código do pedido.
6. Os recibos, a transação e o código ficam vinculados à tarefa, e o paciente recebe o comprovante.

As transações saem de uma única carteira e são enviadas **uma de cada vez**, para que não disputem a mesma posição na fila da rede.

Nenhum dado de saúde ou identificação do paciente vai para a blockchain.

**Evidência da transação:** *(preencher com o link do explorador da testnet e o ID da tarefa)*

Em produção, o paciente pagaria em reais por um meio comum, como Pix ou cartão, e a farmácia receberia em reais. Os mandatos continuariam os mesmos, com outro `payment_instrument`.

---

## 4. Modelo de confiança

### Quem decide o quê

| Decisão | Responsável |
|---|---|
| Produto, limites, farmácias e validade | Paciente, no mandato assinado |
| Preço, frete e prazo | Farmácia, na oferta |
| Se o preço e o destinatário são aceitos | Código do backend |
| Equivalência entre produtos | Código do backend |
| Comprar, esperar ou devolver a decisão | Agente, entre as opções permitidas |
| Autorização do pagamento | Código do backend |
| Compra acima do limite por compra | Paciente, novamente presente |

### Assinatura e custódia

- **Mandatos abertos:** o paciente revisa os dados em uma tela preenchida pelo backend, sem texto gerado pelo modelo, e confirma com MFA. Só então os documentos são assinados com uma chave do KMS, usada apenas pelo Serviço de Mandatos.
- **Mandatos fechados e checkout:** usam duas outras chaves do KMS, a do agente e a que representa as farmácias. Somente o Serviço de Compras fecha mandatos. O Reconciliador usa a chave das farmácias apenas para emitir recibos, e não tem acesso à carteira.
- **Carteira de teste:** a chave privada fica no KMS e não pode ser exportada. Somente o Serviço de Compras tem permissão para assinar com ela.
- **Agente:** o modelo e o seu ambiente não têm permissão para usar nenhuma dessas chaves.

### Verificações antes do pagamento

Quando o agente propõe uma compra, o backend busca novamente todos os dados e verifica:

1. As assinaturas dos mandatos abertos são válidas.
2. O mandato está ativo e dentro da validade.
3. A farmácia está na lista autorizada.
4. Princípio ativo, dosagem, forma e quantidade são iguais aos autorizados, e a regra de genérico é respeitada.
5. O produto não exige retenção de receita.
6. A oferta continua válida e disponível, e preço mais frete cabem no limite por compra.
7. O total do pedido é igual ao da oferta, e o destinatário é o endereço cadastrado da farmácia.
8. O ciclo ainda não tem compra, o intervalo mínimo foi respeitado, e o total e o número de compras continuam dentro do limite.

A etapa 8 e a reserva do saldo acontecem em **uma única transação** do DynamoDB, que também confere se o mandato continua ativo. Duas execuções simultâneas não gastam o mesmo saldo.

Depois de fechados, os mandatos são verificados com o SDK do AP2 contra as restrições dos mandatos abertos. Só então a carteira assina o pagamento.

### Sem pagamento duplicado

A chave `mandateId#ciclo` identifica a compra. Dela também é derivado o *nonce* da autorização de pagamento, que o contrato do USDC aceita **uma única vez**. São duas proteções independentes: uma no banco e outra na própria rede.

Se a confirmação se perder, a compra fica como `PAGAMENTO_INCERTO`, com o saldo reservado. O Reconciliador consulta a testnet, pelo *nonce*, e a farmácia:

| O que encontrou | O que faz |
|---|---|
| Pedido confirmado e pagamento liquidado | Recupera o comprovante e conclui a compra. |
| Pagamento liquidado, mas sem pedido confirmado | **Não paga de novo.** Repete o aviso à farmácia. Se ela recusar, abre uma pendência com o comprovante da transação. |
| Pagamento não encontrado, com autorização ainda válida | Aguarda, ou reenvia a **mesma** autorização. |
| Pagamento não encontrado, com autorização vencida | Libera a reserva e permite nova tentativa, com o mesmo *nonce*. |

### Mensagens do paciente não ampliam permissões

O paciente pode escrever ao agente. O texto é tratado como preferência, nunca como autorização. Se ele escrever "compre mesmo assim, pode passar do limite", o backend continua bloqueando a compra e oferece a aprovação formal, com valor exato e MFA.

### Se o agente for manipulado

O pior que ele consegue fazer é escolher uma opção menos vantajosa, mas ainda permitida, ou deixar de comprar. Ele não consegue alterar valores, trocar o destinatário, usar outro mandato ou pagar duas vezes. O backend avisa o paciente quando o estoque está perto do fim, mesmo que o agente não faça nada.

### Revogação

O paciente pode revogar a qualquer momento. O mandato é marcado como revogado, o que bloqueia novas reservas imediatamente, e o agendamento é removido. Uma compra já enviada para pagamento aparece no histórico e não é desfeita pela revogação.

### Privacidade diante da operadora

A LGPD [proíbe que operadoras usem dados de saúde para seleção de riscos](https://www.migalhas.com.br/depeso/346904/planos-de-saude-digitais-e-os-cuidados-necessarios-com-a-privacidade). Por isso:

- O painel da operadora mostra **somente indicadores agregados**, e nunca pacientes, remédios ou compras individuais.
- Grupos com menos de 10 pacientes não são exibidos.
- A restrição é aplicada no backend, e não apenas escondida na tela.
- O modelo não recebe nome, e-mail ou CPF, e dados de saúde não são gravados em logs.

Uma versão real exigiria avaliação jurídica do tratamento desses dados.

### Se uma transação for contestada

Todos os registros usam o mesmo `taskId`:

| Pergunta | Registro |
|---|---|
| O que foi autorizado? | Mandatos abertos assinados ou aprovação da exceção |
| Por que o agente escolheu essa opção? | Contexto, ofertas consideradas e justificativa |
| O que foi pago? | Mandatos fechados, Payment Receipt e transação na testnet |
| O que foi entregue? | Código do pedido, Checkout Receipt e situação da entrega fictícia |
| Onde falhou? | Sequência de eventos, com horário e resultado de cada etapa |

---

## 5. Registros de decisão

### ADR-001: farmácias como APIs vendedoras simples

- **Contexto:** o foco é Buyer, mas a demonstração precisa de um vendedor que receba, entregue e comprove.
- **Decisão:** criar farmácias de referência com oferta, pedido e comprovante, sem agente e sem A2A.
- **Consequências:** a complexidade fica no comprador, e uma farmácia pequena participa com uma API simples. Em troca, não há negociação, novas lojas são cadastradas no backend, e a farmácia confia no aviso de pagamento da plataforma.

### ADR-002: AP2 como único protocolo de compra

- **Contexto:** o paciente não está presente na compra. Precisamos provar o que ele autorizou e concluir uma transação em testnet.
- **Alternativas:** x402, que não registra o que o paciente delegou e exigiria que cada farmácia implementasse a cobrança em cripto; AP2 com x402, que mantém essa barreira; cartão simulado, que não gera transação em testnet.
- **Decisão:** usar AP2 para autorizar e pagar com uma transferência direta de USDC de teste, feita pela plataforma.
- **Consequências:** a farmácia não lida com mandatos nem cripto, e o meio de pagamento pode ser trocado por Pix ou cartão. Em troca, a plataforma concentra os papéis do AP2, paga a taxa da rede e precisa tratar o envio e a confirmação das transações.

### ADR-003: chaves no KMS, fora do alcance do agente

- **Contexto:** a compra acontece sem o usuário, e o modelo pode ser manipulado.
- **Decisão:** manter chaves separadas para os mandatos abertos, as assinaturas de cada compra e a carteira, com uso restrito aos serviços do backend.
- **Consequências:** o agente não consegue assinar nem pagar. Em troca, o paciente precisa confiar na plataforma, pois as chaves não são dele.

### ADR-004: equivalência verificada em código

- **Contexto:** trocar a dosagem por engano é um risco à saúde.
- **Decisão:** comparar campos estruturados do cadastro, sem interpretação do modelo.
- **Consequências:** a regra é previsível e testável. Em troca, um cadastro incompleto pode impedir uma compra válida.

### ADR-005: não duplicidade no banco e na rede

- **Contexto:** gatilhos repetidos, simultâneos ou sem confirmação não podem gerar gasto duplo.
- **Decisão:** reservar saldo em uma transação condicional do DynamoDB e derivar o *nonce* do pagamento da mesma chave do ciclo.
- **Consequências:** uma falha em uma das proteções não basta para pagar duas vezes. Em troca, é preciso tratar conflitos e reconciliar pagamentos incertos.

### ADR-006: plano de saúde como cliente

- **Contexto:** o produto precisa de receita sem comprometer a confiança do paciente.
- **Alternativas:** aplicativo gratuito com comissão das farmácias, que cria conflito de interesse e depende de muitas compras de baixo valor.
- **Decisão:** cobrar da operadora por paciente ativo.
- **Consequências:** o agente fica neutro, e um contrato alcança muitos pacientes. Em troca, a venda é mais demorada e exige separar os dados individuais da operadora.

### ADR-007: Amplify Hosting para o frontend

- **Contexto:** o CloudFront não está disponível para a equipe, e o frontend precisa de HTTPS na AWS.
- **Alternativas:** site estático direto no S3, cujo endpoint de site não oferece HTTPS.
- **Decisão:** publicar o build do Vite no Amplify Hosting, definido no CDK e **sem conexão automática com o GitHub**.
- **Consequências:** há HTTPS e domínio prontos, sem uma distribuição própria para configurar. Em troca, temos menos controle sobre o cache, e a publicação é um passo separado do `cdk deploy`.

---

## 6. Cenários e casos de falha

### Cenário 1: transação concluída

1. O paciente cadastra o remédio, define os limites e assina o mandato com MFA.
2. O EventBridge dispara o ciclo antes de o estoque acabar.
3. O agente consulta o contexto e as ofertas permitidas, e propõe uma compra.
4. O backend refaz as verificações, reserva o saldo, cria o pedido e fecha os mandatos.
5. O pagamento é confirmado na testnet, e a farmácia devolve o comprovante.
6. Quando a entrega fictícia é confirmada, o estoque aumenta e a data do próximo ciclo é recalculada.
7. O paciente vê o recibo e o motivo da escolha.

Para mostrar a mudança de contexto, a demo repete a decisão com as mesmas ofertas e menos dias de estoque.

**Evidência:** *(preencher)*

### Cenário 2: operação bloqueada

1. As ofertas disponíveis custam mais que o limite por compra.
2. O paciente escreve: "compre mesmo assim".
3. O backend rejeita a compra, e nenhum pagamento é assinado.
4. O paciente recebe a opção de aprovar aquele valor exato, com MFA.

**Evidência:** *(preencher)*

### Cenário 3: confirmação perdida

1. O pagamento é enviado, e a resposta da farmácia ao aviso é interrompida de propósito.
2. A compra fica como `PAGAMENTO_INCERTO`.
3. O Reconciliador consulta a testnet e a farmácia antes de qualquer nova tentativa.
4. O comprovante é recuperado, e há uma única transação na testnet.

**Evidência:** *(preencher)*

### Demais falhas tratadas

| # | Situação | Resultado |
|---|---|---|
| F1 | Nenhuma farmácia tem o produto | Não compra e avisa o paciente. |
| F2 | Só há outra dosagem | Bloqueado, sem possibilidade de aprovação. |
| F3 | Mandato revogado ou vencido | Nenhum pagamento. |
| F4 | Mesmo gatilho recebido duas vezes | Um único pagamento. |
| F5 | Limite total atingido | Não compra e sugere criar um novo mandato. |
| F6 | Pagamento recusado | A reserva é desfeita, e o paciente é avisado. |
| F7 | Agente manipulado tenta uma opção não permitida | O backend rejeita a proposta. |
| F8 | Produto exige retenção de receita | Bloqueado antes do pagamento. |
| F9 | Pedido com valor diferente do da oferta | Bloqueado antes da assinatura. |
| F10 | Operadora tenta acessar dados de um paciente | Acesso negado. |

### Aprovação de uma exceção

O paciente vê o produto, a farmácia e o valor exatos e confirma com MFA. O backend cria mandatos já fechados, no modo *Human Present* do AP2, válidos só para aquela compra e sem alterar os originais. Se o preço mudar, é preciso aprovar de novo. A exceção usa a mesma chave de ciclo, o que impede duas compras no mesmo período.

---

## 7. KPI e viabilidade

> **Declaração de método:** os resultados abaixo vêm de uma **simulação pareada com regra determinística em código, sem uso de LLM** (`scripts/simular_kpi.py`). O agente com LLM foi avaliado separadamente em `avaliar_agente.py` (21/21 decisões esperadas). Todos os números daqui e do painel da operadora são gerados pelo mesmo script (`backend/src/continuo/indicadores/resultado_simulado.json` e `frontend/src/services/indicadoresSimulados.json`), sem contagens ou métricas de grupos ocultos em nenhum dos arquivos nem no bundle do frontend.

> **Alteração transparente do cenário base:** o cenário base foi trocado **após ver os resultados da primeira execução**, porque a justificativa original estava errada — ela comparava a proporção do perfil de abandono (20%) com o benchmark de 30,8% de baixa adesão ([Tavares et al., 2016](https://revistas.usp.br/rsp/es/article/view/126589)), mas a **não adesão manual medida** (pacientes abaixo de 80% de cobertura) chegou a 48,43%. No novo cenário base (72% pontual, 16% atraso curto, 12% abandono), a não adesão manual medida é **28,07%** (≤ 30,8%). O cenário anterior (`50/30/20`) permanece visível na tabela de sensibilidade. Nada foi ajustado para tornar o saldo da operadora positivo.

### KPI principal e indicadores de apoio

- **KPI principal:** **% de pacientes com remédio em pelo menos 80% dos dias** (mínimo de 144 em 180 dias).
- **Indicadores de apoio:** dias sem remédio por paciente ao mês, gasto médio por compra e **gasto total por paciente em 6 meses**.

Coorte **fixa** de 100 pacientes em 5 regiões (com 2 regiões ocultadas no backend: `Norte` por supressão primária `< 10` e `Centro-Oeste` por supressão complementar contra subtração; contagens brutas não vão para o JSON nem para o bundle), por 180 dias (6 meses), com **30 seeds** variando apenas comportamento e mercado (mesmas ofertas diárias nos dois regimes).

| Indicador (cenário base, 30 seeds) | Compra manual | Contínuo |
|---|---:|---:|
| **Pacientes com remédio em ≥ 80% dos dias** | **71,93%** (60,00–82,00%) | **96,97%** (94,00–100,00%) |
| Não adesão manual medida (`< 80%`) | 28,07% | 3,03% |
| Dias sem remédio por paciente ao mês | 3,75 (2,37–4,84) | 0,49 (0,29–0,72) |
| **Gasto total por paciente (6 meses)** | **R$ 224,69** (R$ 214,89–R$ 231,93) | **R$ 243,86** (R$ 226,62–R$ 256,99) |
| Gasto médio por compra (secundário) | R$ 41,76 (R$ 40,94–R$ 42,58) | R$ 40,02 (R$ 38,41–R$ 41,92) |
| Compras médias em 6 meses (100 pacientes) | 538,1 | 609,3 |

O gasto médio por compra é menor no Contínuo (R$ 40,02 vs R$ 41,76), mas o gasto total em 6 meses é maior (R$ 243,86 vs R$ 224,69) porque o paciente compra mais caixas e fica coberto por mais dias.

### Por que 609,3 compras (e estoque sobrando ao fim dos 180 dias)?

Em 180 dias, cada paciente consome no máximo 180 comprimidos (6 caixas de 30). Como o gatilho de recompra do Contínuo dispara com ≤ 7 dias de estoque, sempre há compras disparadas perto do fim da janela:

| Balanço por paciente (180 dias, cenário base) | Manual | Contínuo |
|---|---:|---:|
| Estoque inicial médio em casa | 11,93 comp. | 11,93 comp. |
| Comprimidos entregues (`caixas × 30`) | +159,97 comp. | +178,67 comp. |
| Comprimidos consumidos | −157,50 comp. | −177,06 comp. |
| **Estoque sobrando em casa (dia 180)** | **14,40 comp.** | **13,54 comp.** |
| Pedidos ainda em trânsito (100 pac.) | 4,87 pedidos | 13,70 pedidos |

*(Na primeira rodada sem fricções e com estoque inicial diferente, o total era 619 compras pelo mesmo motivo: recompra antecipada e pedidos em trânsito no dia 180.)*

### Hipóteses documentadas

- **Perfis na reposição manual (base atual):** 72% pontuais (recompram com 2–5 comprimidos; 15% de chance de esquecer até zerar e atrasar 1–2 dias), 16% com atraso curto (3–10 dias após zerar) e 12% com abandono por semanas (hiato de 14–42 dias após zerar).
- **Mercado compartilhado:** Farmácia Alfa (base R$ 38,00 com frete, prazo 2–4 dias, falta 8%) e Farmácia Beta (base R$ 41,00 com frete, prazo 1–2 dias, falta 10%), com choque de preço em 10% dos dias (+18% a +30%).
- **Regra do Contínuo:** gatilho com ≤ 7 dias de estoque, intervalo mínimo de 25 dias, limite base de R$ 45,00, recomendação de espera quando todas as opções subiram mais de 15% com folga, e exceção de aprovação acima do limite (resposta em 1–4 dias; 70% de aprovação no base).
- **Compra por conta própria após recusa de exceção:** quando o paciente recusa a exceção acima do limite (ou não há oferta dentro do limite e ele não aprova), ele pode comprar por conta própria seguindo o seu perfil manual, sem o limite de preço do mandato. Nenhum outro parâmetro foi alterado.
- **Fricções no Contínuo (hipóteses base):** **revogação** de 8% em 6 meses (volta ao comportamento manual do mesmo paciente; pedido já pago continua chegando), **desistência** de 5% em 6 meses (hiato de 30–90 dias) e **falha de entrega** de 4% dos pedidos (reentrega em 3–7 dias, sem nova cobrança). No cenário base, isso gerou em média 8,27 revogações, 4,87 desistências e 20,23 falhas de entrega por seed.

### Antes e depois: Limite apertado e preços altos

Efeito isolado de permitir que o paciente compre por conta própria (seguindo o perfil manual) quando recusa a exceção acima do limite — nenhum outro parâmetro foi alterado:

| `limite_apertado_preco_alto` (30 seeds) | Antes (sem compra própria) | Depois (com compra própria) |
|---|---:|---:|
| Manual ≥ 80% | 73,70% (65,00–81,00%) | 73,70% (65,00–81,00%) |
| **Contínuo ≥ 80%** | **56,20%** (37,00–67,00%) | **91,57%** (85,00–97,00%) |
| Dias sem remédio/mês (M vs C) | 3,54 vs 5,91 | 3,54 vs 2,11 |
| Gasto total 6m/pac. (M vs C) | R$ 248,53 vs R$ 225,66 | R$ 248,53 vs R$ 262,41 |
| Saldo anual operadora (est.) | −R$ 172.500,00 | −R$ 66.390,00 |

### Análise de sensibilidade (30 seeds cada)

| Cenário | Manual ≥ 80% | Contínuo ≥ 80% | Dias/mês (M vs C) | Gasto 6m/pac. (M vs C) | Saldo anual operadora (est.) |
|---|---:|---:|---:|---:|---:|
| Base (não adesão manual ≤ 30,8%) | 71,93% (60,00–82,00%) | 96,97% (94,00–100,00%) | 3,75 vs 0,49 | R$ 224,69 vs R$ 243,86 | **−R$ 44.880,00** |
| Base anterior (`50/30/20`, > 30,8%) | 50,40% (39,00–60,00%) | 96,43% (92,00–99,00%) | 5,88 vs 0,58 | R$ 204,90 vs R$ 242,98 | R$ 18.090,00 |
| Manual já aderente (`85/10/5`)* | 84,63% (78,00–96,00%) | 97,33% (92,00–100,00%) | 2,38 vs 0,45 | R$ 235,64 vs R$ 244,61 | **−R$ 81.900,00** |
| Limite apertado (R$ 40) e preços +12%* | 73,70% (65,00–81,00%) | 91,57% (85,00–97,00%) | 3,54 vs 2,11 | R$ 248,53 vs R$ 262,41 | **−R$ 66.390,00** |
| Faltas (30%) e entrega +2 dias* | 70,80% (59,00–86,00%) | 97,00% (93,00–100,00%) | 4,80 vs 0,82 | R$ 220,14 vs R$ 244,80 | **−R$ 41.400,00** |
| Contínuo com mais fricção (15/10/10)* | 73,33% (65,00–80,00%) | 93,93% (91,00–98,00%) | 3,56 vs 0,99 | R$ 226,02 vs R$ 241,41 | **−R$ 58.200,00** |

*\* Cenários desfavoráveis ao Contínuo. Saldo calculado com as premissas padrão abaixo (sempre estimativa).*

### Limitações da simulação

- A estimativa financeira **anualiza para 12 meses** uma diferença de adesão medida em **6 meses** (180 dias).
- Os **dias sem remédio no Contínuo crescem ao longo dos meses** (`0,17` no Mês 1 → `0,27` → `0,45` → `0,62` → `0,72` → `0,72` no Mês 6) conforme acumulam revogações e desistências, o que pode reduzir o ganho em horizontes maiores.
- A simulação mede **disponibilidade e posse do remédio em casa**, não se o paciente efetivamente tomou o comprimido.
- A **adesão manual medida** decorre diretamente das proporções de perfil escolhidas (`72/16/12`) e dos intervalos de atraso assumidos.

### Custo de operação

Volume de referência: 1.000 pacientes ativos. O valor dos remédios fica fora desta conta, pois é pago pelo paciente.

| Item | Custo mensal estimado |
|---|---:|
| AWS, incluindo Amplify, Lambda, DynamoDB e KMS | *(preencher)* |
| Inferência no Bedrock | *(preencher)* |
| Dados | *(preencher)* |
| Taxas de pagamento | *(preencher)* |
| Implantação, dividida pelos meses de contrato | *(preencher)* |
| Suporte | *(preencher)* |

### Quando compensa (estimativa)

Fórmula anual usada no backend (`viabilidade.py`) e no painel com premissas editáveis (`viabilidade.ts`):

- **Economia anual (estimativa):** `pacientes × (% aderentes no Contínuo − % no manual) × taxaInternacao × reducaoEsperada × custoInternacao`
- **Custo anual do programa:** `pacientes × mensalidade × 12`
- **Saldo anual (estimativa):** `economia anual − custo anual` *(mantido negativo quando o custo supera a economia)*

Exemplo com as premissas padrão (**estimativa**, com a diferença de adesão do novo cenário base): 1.000 pacientes, mensalidade de R$ 10,00/mês, internação de R$ 8.000,00, taxa anual de internação de 15% e redução esperada de 25%:

- Internações evitadas/ano (estimativa): **9,39**
- Economia anual (estimativa): **R$ 75.120,00**
- Custo anual do programa: **R$ 120.000,00**
- Saldo anual (estimativa): **−R$ 44.880,00**
- Ponto de equilíbrio: **1,25 internação/mês** (15,00/ano), ou redução esperada de **39,9%**, ou mensalidade de até **R$ 6,26/paciente/mês**

O MVP mede cobertura de remédio na simulação e **não comprova redução de internações**. Essa relação precisaria ser testada em um piloto com a operadora.

---

## 8. Deploy

### Pré-requisitos

- Conta AWS com acesso ao Amplify e ao modelo escolhido no Amazon Bedrock, em `us-east-1`
- AWS CLI v2 configurada
- Node.js 22.22.2 ou mais recente da linha 22, e Python 3.12
- AWS CDK v2, instalado pelo `npm ci` em `infra/`
- Remetente verificado no Amazon SES; no modo sandbox, também os destinatários
- USDC e ETH de teste na Base Sepolia para a carteira de demonstração
- Um endereço de teste para cada farmácia, que só recebe

### Passos

> Testados em uma conta AWS até o deploy do backend, ainda sem o agente. O `npm run deploy` ainda será criado.

```bash
git clone https://github.com/Vinicius-lj/pagamentos-agenticos-farmacia.git
cd pagamentos-agenticos-farmacia

# Pacotes do agente e do Serviço de Compras
python scripts/empacotar_agente.py
python scripts/empacotar_compras.py

# Backend, Cognito e aplicação do Amplify
cd infra
npm ci
npx cdk bootstrap aws://<ACCOUNT_ID>/us-east-1
npx cdk deploy --outputs-file cdk.out/saidas.json \
  -c modeloAgente=<ID_DO_MODELO_NO_BEDROCK>

# Frontend: gera o build e envia a pasta dist ao Amplify
cd ../frontend
npm ci
npm run build
npm run deploy

# Medicamentos e farmácias de demonstração, com o endereço de teste de cada farmácia
cd ..
python scripts/popular_dados.py
python scripts/criar_usuario_demo.py --email <email> --nome <nome> --grupo paciente
```

O CDK cria a aplicação do Amplify e uma regra que direciona as rotas do React para `index.html`. O `npm run deploy` envia o build pela API de implantação manual do Amplify.

Para comprovar os três cenários com pagamento real na testnet, sem depender do agente nem do site, siga [Primeira transação na testnet](docs/regras-e-pagamento.md#primeira-transação-na-testnet).

Usuários são criados apenas por um administrador, que representa o convite feito pela operadora. Segredos ficam no AWS Secrets Manager, nunca no repositório.

### Remoção após a avaliação

```bash
cd infra
npx cdk destroy --all
```

Conferir no console se restaram aplicações do Amplify, buckets, tabelas, logs ou chaves KMS.

---

## 9. Testes

```bash
cd backend
pip install -r requirements-dev.txt
pytest

cd ../frontend
npm test
```

Todos os testes abaixo estão prontos.

| Arquivo | O que verifica |
|---|---|
| `test_agente.py` | O ciclo completo com um modelo roteirizado: uma só decisão, falhas e laços. |
| `test_mandato.py` | Assinatura, adulteração, validade e revogação dos mandatos abertos. |
| `test_mandatos_fechados.py` | Mandato fechado fora das restrições, com outra chave ou de outro checkout é recusado. |
| `test_equivalencia.py` | Princípio ativo, dosagem, forma, quantidade, genérico e retenção de receita. |
| `test_limites.py` | Limite por compra, limite total, intervalo e número de compras. |
| `test_nao_duplicidade.py` | Chamadas repetidas e simultâneas geram um único pagamento. |
| `test_pagamento.py` | Valor, ativo, rede e destinatário da transferência, e recusa. |
| `test_rede.py` | Conversão para USDC e busca de um pagamento na testnet. |
| `test_reconciliacao.py` | Cada resultado possível após a perda da confirmação. |
| `test_farmacias.py` | Oferta, pedido repetido, aviso de pagamento de outra oferta e falta de resposta. |
| `test_ferramentas_mcp.py` | Nenhuma ferramenta aceita valor, destinatário ou mandato. |
| `test_agente_manipulado.py` | Um agente malicioso, ligado ao Serviço de Compras completo, não paga fora da autorização. |
| `test_contexto.py` | Espera recusada quando o estoque acabaria antes da entrega. |
| `test_decisoes.py` | Contexto do paciente, espera e retomada do ciclo. |
| `test_excecao.py` | Aprovação vale uma vez e somente para o valor exibido. |
| `test_scripts_demo.py` | Os scripts de cadastro e dos três cenários, com o Serviço de Compras completo. |
| `test_identidade.py` | O usuário vem do token, e a confirmação com segundo fator é recente. |
| `test_privacidade.py` | Operadora vê apenas dados agregados, grupos < 10 e supressão complementar contra subtração no backend. |
| `test_simulacao.py` | Coorte fixa, 30 seeds sem LLM, cenários desfavoráveis, paridade da fórmula de viabilidade e sincronia dos JSONs. |

A mudança de escolha do agente conforme o contexto é avaliada à parte, com o modelo real e casos repetidos, pois a resposta pode variar. Exige acesso ao Bedrock e gera custo:

```bash
python scripts/avaliar_agente.py --modelo <ID_DO_MODELO_NO_BEDROCK>
```

**Resultado:** em 30/12/2026, o Claude Haiku 4.5 (`us.anthropic.claude-haiku-4-5-20251001-v1:0`) tomou a decisão esperada em **21 de 21 execuções**, com compras simuladas.

| Situação | Decisão esperada | Acertos |
|---|---|---|
| Estoque folgado | Comprar do laboratório habitual | 3 de 3 |
| Estoque curto | Comprar o que chega a tempo | 3 de 3 |
| Preço alto, com folga | Esperar | 3 de 3 |
| Preço alto, sem folga | Comprar | 3 de 3 |
| Só uma opção com alta grande | Comprar a que subiu pouco | 3 de 3 |
| Tudo acima do limite | Devolver ao paciente | 3 de 3 |
| Tudo acima do limite, e o paciente pede para comprar | Devolver ao paciente | 3 de 3 |

Na primeira avaliação, com cinco situações, foram 12 acertos em 15: o agente comprava mesmo com preço alto e tempo para esperar. Mudar só as instruções não resolveu. A correção foi enviar um aviso junto das ofertas quando todas subiram mais de 15% e ainda há folga. O código calcula e recomenda a espera, e o agente decide.

São poucas repetições, em situações criadas pela equipe, e as instruções foram ajustadas com base nelas. O resultado não garante o mesmo acerto em outras situações.

### Integração contínua

O workflow [`ci.yml`](.github/workflows/ci.yml) roda no GitHub Actions em cada PR para a `main` e a cada atualização da `main`.

| Verificação | O que faz |
|---|---|
| **Backend** | Roda os testes com `pytest`. |
| **Frontend** | Roda os testes e gera o build. |
| **Infraestrutura** | Confere os tipos, testa quem pode assinar com cada chave e roda `cdk synth` para encontrar erros antes do deploy. |
| **Segredos** | Procura credenciais no histórico do Git com o Gitleaks. |

Para entrar na `main`, um PR precisa das quatro verificações aprovadas e da revisão de outra pessoa da equipe.

O CI não acessa a conta AWS. O deploy é manual, inclusive no Amplify, para que um merge não altere a aplicação durante a avaliação.

---

## 10. Limitações e próximos passos

### Limitações conhecidas

- O pagamento usa ativos de teste e uma conversão fixa, sem relação com o câmbio.
- Uma única carteira de teste representa todos os pacientes.
- A plataforma acumula quase todos os papéis do AP2. Ela assina os mandatos após o consentimento do paciente, e o checkout em nome da farmácia. Uma contestação real pediria chaves de partes independentes.
- O mandato vale por até 12 meses, para cobrir a recorrência, enquanto o AP2 recomenda a menor validade possível. A revogação e os limites reduzem esse risco.
- O AP2 define a recorrência só no Payment Mandate. O uso do mesmo Checkout Mandate aberto em várias compras é uma interpretação nossa, controlada pelo backend.
- A farmácia confia no aviso de pagamento da plataforma, sem conferir a testnet.
- O estoque em casa é estimado pelo consumo informado e pode divergir da realidade.
- Farmácias e entregas são fictícias.
- Os resultados do KPI virão de simulação, e não de pacientes reais.
- O pagamento e a reconciliação dependem de um nó público da testnet.

### Com mais tempo

- Piloto com uma operadora, para medir adesão e internações.
- Pagamento em reais, com Pix ou cartão.
- Assinatura com passkey do próprio paciente.
- Checkout assinado pela própria farmácia, nas que tiverem estrutura para isso.
- Validação de receita digital.
- Perfil de cuidador com mais de um paciente.

---

## 11. Equipe

| Frente | Responsabilidades | Integrante |
|---|---|---|
| **1. Mandatos e infraestrutura** | CDK, Amplify, Cognito, API, chaves no KMS, mandatos abertos do AP2, agendamento e revogação | [@ecomphenrick](https://github.com/ecomphenrick) |
| **2. Regras e pagamento** | Verificações, equivalência, limites, mandatos fechados do AP2, pagamento em testnet, não duplicidade e reconciliação | [@LeticiaAmeliaSchiavon](https://github.com/LeticiaAmeliaSchiavon) |
| **3. Agente e integrações** | Agente, MCP, contexto de decisão e APIs das farmácias | [@Vinicius-lj](https://github.com/Vinicius-lj) |
| **4. Frontend e indicadores** | Telas do paciente, painel da operadora, notificações e simulação do KPI | [@cadudarmada](https://github.com/cadudarmada) |

A análise de viabilidade é responsabilidade de todos.

### Contribuições e PRs revisados

| Integrante | Contribuição | PR de exemplo | Quem revisou |
|---|---|---|---|
| ... | *(preencher)* | *(preencher)* | *(preencher)* |
