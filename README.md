# Contínuo: reposição automática de medicamentos de uso contínuo

> Projeto final de Agentic Payments · **Foco Buyer** · compra sem o usuário presente (*Human Not Present*)

O plano de saúde oferece o Contínuo como benefício aos seus pacientes crônicos. O paciente autoriza uma vez, com limites claros, a recompra da sua medicação. Antes de o remédio acabar, um agente compara as ofertas das farmácias, decide se compra, espera ou pede aprovação, e paga dentro do que foi autorizado.

**Frontend:** `https://main.<appId>.amplifyapp.com` *(preencher após o deploy)*

> **Situação atual:** este documento descreve o planejado. Hoje o repositório contém a estrutura inicial, uma rota de saúde e o CI. Os itens marcados com *(preencher)* dependem de resultados que ainda não existem.

## Sumário

1. [Problema, cliente e proposta](#1-problema-cliente-e-proposta)
2. [Arquitetura](#2-arquitetura)
3. [Protocolos e pagamento](#3-protocolos-e-pagamento)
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
- As farmácias **não pagam comisão**. Assim, o agente não tem incentivo para favorecer uma loja.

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
    KMSC[KMS<br/>chave da carteira]
    DB[(DynamoDB)]
    NOT[Notificações<br/>Lambda + SES]
    FA[API Farmácia Alfa<br/>Lambda]
    FB[API Farmácia Beta<br/>Lambda]
  end

  FAC[Facilitador x402]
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
  COM --> KMSM
  COM -->|assina pagamento| KMSC
  COM -->|oferta e pedido x402| FA
  COM -->|oferta e pedido x402| FB
  FA --> FAC
  FB --> FAC
  FAC --> NET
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
| **Serviço de Mandatos** | Cria, assina e revoga mandatos, e cria ou remove o agendamento. |
| **EventBridge Scheduler** | Dispara os ciclos, as novas consultas e a reconciliação. |
| **Iniciador do ciclo** | Inicia o agente com uma sessão vinculada a um único mandato e ciclo. |
| **Agente Comprador** | Único agente. Decide entre comprar, esperar ou devolver a decisão ao paciente. |
| **Servidor MCP** | Expõe ao agente um conjunto restrito de ferramentas. |
| **Serviço de Compras** | Consulta ofertas, aplica as regras, reserva saldo, paga e atualiza o estoque. |
| **Reconciliador** | Descobre o resultado de pagamentos sem confirmação antes de qualquer nova tentativa. |
| **APIs das farmácias** | Vendedores de referência: informam a oferta, cobram por x402 e devolvem o comprovante. |
| **Indicadores agregados** | Calcula o KPI para a operadora, sem dados individuais. |
| **Notificações** | Avisa o paciente. O e-mail não cita o remédio, que só aparece após o login. |

### API das farmácias

As farmácias são APIs comuns, sem agente e sem LLM.

| Rota | O que faz |
|---|---|
| `GET /ofertas/{sku}` | Informa disponibilidade, preço, frete e prazo. |
| `POST /pedidos` | Sem pagamento, responde `402` com as condições. Com pagamento válido, confirma o pedido. |
| `GET /pedidos/{referencia}` | Informa a situação do pedido e devolve o comprovante. |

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

A farmácia confere se o pagamento corresponde à oferta e ao pedido antes de confirmá-lo. A `referencia` é única por mandato e ciclo: repeti-la devolve o mesmo pedido. A farmácia recebe apenas os dados necessários para a entrega fictícia.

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
| `.github/workflows/` | Integração contínua. |

### Dados no DynamoDB

| Tabela | Conteúdo |
|---|---|
| `Mandatos` | Documento assinado, situação, total gasto e quantidade de compras. |
| `Produtos` | Características usadas para verificar a equivalência. |
| `Farmacias` | Lojas autorizadas e o endereço de recebimento de cada uma. |
| `Estoques` | Quantidade estimada em casa e consumo diário informado pelo paciente. |
| `Compras` | Uma compra por mandato e ciclo, com situação, transação e comprovante. |
| `Excecoes` | Decisões pendentes do paciente. |
| `Eventos` | Histórico de cada tarefa, usado na auditoria. |

---

## 3. Protocolos e pagamento

| Protocolo | Usamos? | Justificativa |
|---|---|---|
| **AP2** | Sim, em estilo adaptado | O paciente autoriza antes e não está presente na compra. Os mandatos registram o que foi delegado. |
| **x402** | Sim | A farmácia cobra na própria chamada HTTP, e o pagamento é liquidado em testnet. |
| **MCP** | Sim, como complemento | Define o conjunto de ferramentas que o agente pode usar. |
| **UCP** | Não | Integra o agente ao checkout de lojas. Nossas farmácias de referência têm uma API própria e simples. |
| **A2A** | Não | Há apenas um agente. |

O AP2 responde **"isto foi autorizado?"**. O x402 responde **"isto foi pago?"**.

### Mandatos

1. **Mandato aberto:** assinado com o paciente presente. Define produto, farmácias, limites, recorrência e validade.
2. **Checkout Mandate:** gerado pelo backend a cada compra, com produto, farmácia e preço exatos. Aponta para o mandato aberto.
3. **Payment Mandate:** autoriza o pagamento exato daquele checkout e indica que o paciente não estava presente.

**Diferença em relação ao AP2:** a farmácia informa o preço, mas não assina o checkout. Quem assina é a plataforma. Por isso descrevemos os mandatos como "no estilo AP2", e não como uma implementação completa.

### Exemplo de mandato aberto

Formato interno simplificado:

```json
{
  "mandateId": "7f0c6c1e-5b0e-4d53-9a43-0d6f3f1f9a11",
  "userId": "usr_001",
  "restricoes": {
    "principioAtivo": "losartana potassica",
    "dosagemMg": 50,
    "forma": "comprimido",
    "quantidade": 30,
    "aceitaGenerico": true,
    "farmacias": ["farmacia-alfa", "farmacia-beta"],
    "maxPorCompraCentavos": 4500,
    "maxTotalCentavos": 54000,
    "intervaloMinimoDias": 25,
    "maxCompras": 12
  },
  "preferencia": "Prefiro o mesmo laboratório, mas troco se a diferença for grande.",
  "validoDe": "2027-01-04T00:00:00Z",
  "validoAte": "2028-01-04T00:00:00Z"
}
```

A `preferencia` orienta a escolha do agente, mas não amplia nenhuma restrição.

### Pagamento em testnet

- **Rede e ativo:** USDC de teste na Base Sepolia, sem valor financeiro.
- **Conversão fixa de demonstração:** R$ 1,00 = 0,01 USDC de teste. Não é uma cotação. Serve para manter os valores pequenos.
- **Quem envia:** uma carteira de teste da plataforma, que representa o saldo dos pacientes no MVP.
- **Quem recebe:** o endereço da farmácia, cadastrado previamente no backend.

Fluxo de uma compra:

1. O backend envia o pedido, e a farmácia responde `402` com valor, ativo, rede e destinatário.
2. O backend compara esses dados com o Checkout Mandate e com o cadastro da farmácia. Qualquer diferença interrompe a compra.
3. O backend assina a autorização de pagamento e repete o pedido.
4. A farmácia valida o pagamento, e o facilitador o liquida na testnet.
5. A farmácia devolve o código do pedido e o identificador da transação, que ficam vinculados à tarefa.

Nenhum dado de saúde ou identificação do paciente vai para a blockchain.

**Evidência da transação:** *(preencher com o link do explorador da testnet e o ID da tarefa)*

Em produção, o paciente pagaria em reais por um meio comum, como Pix ou cartão. A testnet demonstra o fluxo de autorização e liquidação.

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

- **Mandatos:** o paciente revisa os dados em uma tela preenchida pelo backend, sem texto gerado pelo modelo, e confirma com MFA. Só então o documento é assinado com uma chave do KMS.
- **Carteira de teste:** a chave privada fica no KMS e não pode ser exportada. Somente o Serviço de Compras tem permissão para assinar com ela.
- **Agente:** não tem permissão para usar nenhuma das duas chaves.

### Verificações antes do pagamento

Quando o agente propõe uma compra, o backend busca novamente todos os dados e verifica:

1. A assinatura do mandato é válida.
2. O mandato está ativo e dentro da validade.
3. A farmácia está na lista autorizada.
4. Princípio ativo, dosagem, forma e quantidade são iguais aos autorizados, e a regra de genérico é respeitada.
5. O produto não exige retenção de receita.
6. A oferta continua válida e disponível, e preço mais frete cabem no limite por compra.
7. Valor, ativo, rede e destinatário da cobrança são os esperados.
8. O ciclo ainda não tem compra, o intervalo mínimo foi respeitado, e o total e o número de compras continuam dentro do limite.

A etapa 8 e a reserva do saldo acontecem em **uma única transação** do DynamoDB, que também confere se o mandato continua ativo. Duas execuções simultâneas não gastam o mesmo saldo.

### Sem pagamento duplicado

A chave `mandateId#ciclo` identifica a compra. Dela também é derivado o *nonce* da autorização de pagamento, que o contrato do USDC aceita **uma única vez**. São duas proteções independentes: uma no banco e outra na própria rede.

Se a confirmação se perder, a compra fica como `PAGAMENTO_INCERTO`, com o saldo reservado. O Reconciliador consulta a farmácia e a testnet:

| O que encontrou | O que faz |
|---|---|
| Pedido confirmado e pagamento liquidado | Recupera o comprovante e conclui a compra. |
| Pagamento liquidado, mas sem pedido confirmado | **Não paga de novo.** Abre uma pendência com o comprovante da transação. |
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
| O que foi autorizado? | Mandato aberto assinado ou aprovação da exceção |
| Por que o agente escolheu essa opção? | Contexto, ofertas consideradas e justificativa |
| O que foi pago? | Checkout Mandate, Payment Mandate e transação na testnet |
| O que foi entregue? | Código do pedido, comprovante e situação da entrega fictícia |
| Onde falhou? | Sequência de eventos, com horário e resultado de cada etapa |

---

## 5. Registros de decisão

### ADR-001: farmácias como APIs vendedoras simples

- **Contexto:** o foco é Buyer, mas a demonstração precisa de um vendedor que receba, entregue e comprove.
- **Decisão:** criar farmácias de referência com oferta, pedido e comprovante, sem agente e sem A2A.
- **Consequências:** a complexidade fica no comprador. Em troca, não há negociação, e novas lojas são cadastradas no backend.

### ADR-002: AP2 para autorizar e x402 para pagar

- **Contexto:** precisamos provar a autorização dada antes da compra e concluir uma transação em testnet.
- **Alternativas:** cartão simulado, que não gera transação em testnet; somente x402, que não registra o que o paciente delegou.
- **Decisão:** usar mandatos no estilo AP2 e liquidar com x402.
- **Consequências:** autorização e pagamento ficam vinculados e verificáveis. Em troca, há dois protocolos para manter e dependência de um facilitador externo.

### ADR-003: chaves no KMS, fora do alcance do agente

- **Contexto:** a compra acontece sem o usuário, e o modelo pode ser manipulado.
- **Decisão:** manter chaves separadas para mandatos e carteira, com uso restrito aos serviços do backend.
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
4. O backend refaz as verificações, reserva o saldo e gera os mandatos.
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

1. O pagamento é enviado, e a resposta da farmácia é interrompida de propósito.
2. A compra fica como `PAGAMENTO_INCERTO`.
3. O Reconciliador consulta a farmácia e a testnet antes de qualquer nova tentativa.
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
| F9 | Cobrança com valor ou destinatário diferente | Bloqueada antes da assinatura. |
| F10 | Operadora tenta acessar dados de um paciente | Acesso negado. |

### Aprovação de uma exceção

O paciente vê o produto, a farmácia e o valor exatos e confirma com MFA. O backend cria um mandato de uso único para aquela compra, sem alterar o original. Se o preço mudar, é preciso aprovar de novo. A exceção usa a mesma chave de ciclo, o que impede duas compras no mesmo período.

---

## 7. KPI e viabilidade

### KPI principal

**Dias sem remédio por paciente ao mês.** Quanto menor, melhor.

Vamos comparar a recompra manual com o Contínuo **nos mesmos pacientes simulados**, com os mesmos preços, prazos, faltas e consumo.

| | Compra manual | Contínuo | Variação |
|---|---:|---:|---:|
| Dias sem remédio por paciente ao mês | *(preencher)* | *(preencher)* | *(preencher)* |

- **Amostra planejada:** 100 pacientes simulados, por 6 meses.
- **Hipóteses a documentar:** atraso na recompra manual, prazos de entrega, faltas nas farmácias e consumo diário.
- **Controle de qualidade:** acompanhar também o gasto médio por compra, para verificar se a melhora não veio de preços maiores.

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

### Quando compensa

**Para a operadora.** Exemplo com valores hipotéticos: 1.000 pacientes a R$ 10 por mês custam R$ 10.000. Se uma internação custar R$ 8.000, o benefício se paga ao evitar **1,25 internação por mês** nesse grupo. Abaixo disso, a economia com internações não cobre a mensalidade.

**Para o Contínuo.** O mínimo de pacientes é o custo fixo mensal dividido pela diferença entre a mensalidade e o custo variável por paciente.

O MVP mede dias sem remédio, e **não comprova redução de internações**. Essa relação precisaria ser testada em um piloto com a operadora.

---

## 8. Deploy

### Pré-requisitos

- Conta AWS com acesso ao Amplify e ao modelo escolhido no Amazon Bedrock, em `us-east-1`
- AWS CLI v2 configurada
- Node.js 22.22.2 ou mais recente da linha 22, e Python 3.12
- AWS CDK v2, instalado pelo `npm ci` em `infra/`
- Remetente verificado no Amazon SES; no modo sandbox, também os destinatários
- USDC de teste na Base Sepolia para a carteira de demonstração

### Passos

> Comandos planejados. Os scripts `npm run deploy` e os da pasta `scripts/` ainda serão criados.

```bash
git clone https://github.com/Vinicius-lj/pagamentos-agenticos-farmacia.git
cd pagamentos-agenticos-farmacia

# Backend, Cognito e aplicação do Amplify
cd infra
npm ci
npx cdk bootstrap aws://<ACCOUNT_ID>/us-east-1
npx cdk deploy --all

# Frontend: gera o build e envia a pasta dist ao Amplify
cd ../frontend
npm ci
npm run build
npm run deploy

# Dados de demonstração
cd ..
python scripts/popular_dados.py
python scripts/criar_usuario_demo.py --email <email> --grupo paciente
```

O CDK cria a aplicação do Amplify e uma regra que direciona as rotas do React para `index.html`. O `npm run deploy` envia o build pela API de implantação manual do Amplify.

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

Testes planejados para as regras críticas. Por enquanto, o backend tem apenas `test_saude.py`.

| Arquivo | O que verifica |
|---|---|
| `test_mandato.py` | Assinatura, adulteração, validade e revogação. |
| `test_equivalencia.py` | Princípio ativo, dosagem, forma, quantidade, genérico e retenção de receita. |
| `test_limites.py` | Limite por compra, limite total, intervalo e número de compras. |
| `test_nao_duplicidade.py` | Chamadas repetidas e simultâneas geram um único pagamento. |
| `test_pagamento_x402.py` | Valor, ativo, rede e destinatário da cobrança, e recusa. |
| `test_reconciliacao.py` | Cada resultado possível após a perda da confirmação. |
| `test_farmacias.py` | Oferta, pedido repetido, pagamento de outra oferta e resposta inválida. |
| `test_ferramentas_mcp.py` | Nenhuma ferramenta aceita valor, destinatário ou mandato. |
| `test_agente_manipulado.py` | Mensagens e propostas não ampliam as restrições. |
| `test_contexto.py` | Espera recusada quando o estoque acabaria antes da entrega. |
| `test_excecao.py` | Aprovação vale uma vez e somente para o valor exibido. |
| `test_privacidade.py` | Operadora vê apenas dados agregados e grupos com 10 pacientes ou mais. |

A mudança de escolha do agente conforme o contexto será avaliada à parte, com casos repetidos, pois a resposta do modelo pode variar.

### Integração contínua

O workflow [`ci.yml`](.github/workflows/ci.yml) roda no GitHub Actions em cada PR para a `main` e a cada atualização da `main`.

| Verificação | O que faz |
|---|---|
| **Backend** | Roda os testes com `pytest`. |
| **Frontend** | Roda os testes e gera o build. |
| **Infraestrutura** | Confere os tipos e roda `cdk synth` para encontrar erros antes do deploy. |
| **Segredos** | Procura credenciais no histórico do Git com o Gitleaks. |

Para entrar na `main`, um PR precisa das quatro verificações aprovadas e da revisão de outra pessoa da equipe.

O CI não acessa a conta AWS. O deploy é manual, inclusive no Amplify, para que um merge não altere a aplicação durante a avaliação.

---

## 10. Limitações e próximos passos

### Limitações conhecidas

- O pagamento usa ativos de teste e uma conversão fixa, sem relação com o câmbio.
- Uma única carteira de teste representa todos os pacientes.
- A plataforma, e não o paciente ou a farmácia, assina os mandatos.
- O estoque em casa é estimado pelo consumo informado e pode divergir da realidade.
- Farmácias e entregas são fictícias.
- Os resultados do KPI virão de simulação, e não de pacientes reais.
- A liquidação depende de um facilitador x402 externo.

### Com mais tempo

- Piloto com uma operadora, para medir adesão e internações.
- Pagamento em reais, com Pix ou cartão.
- Assinatura com passkey do próprio paciente.
- Ofertas assinadas pela farmácia.
- Validação de receita digital.
- Perfil de cuidador com mais de um paciente.

---

## 11. Equipe

| Frente | Responsabilidades | Integrante |
|---|---|---|
| **1. Mandatos e infraestrutura** | CDK, Amplify, Cognito, API, chaves no KMS, agendamento e revogação | ... |
| **2. Regras e pagamento** | Verificações, equivalência, limites, x402, não duplicidade e reconciliação | ... |
| **3. Agente e integrações** | Agente, MCP, contexto de decisão e APIs das farmácias | [@Vinicius-lj](https://github.com/Vinicius-lj) |
| **4. Frontend e indicadores** | Telas do paciente, painel da operadora, notificações e simulação do KPI | ... |

A análise de viabilidade é responsabilidade de todos.

### Contribuições e PRs revisados

| Integrante | Contribuição | PR de exemplo | Quem revisou |
|---|---|---|---|
| ... | *(preencher)* | *(preencher)* | *(preencher)* |
