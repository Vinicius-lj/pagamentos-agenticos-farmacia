# Contínuo: reposição automática de medicamentos de uso contínuo

> Hackathon de Pagamentos Agênticos · **Trilha B: Human Not Present**

O usuário autoriza uma vez, com limites claros, a recompra da sua medicação de uso contínuo. Na data certa, um agente verifica quais farmácias têm o remédio, escolhe uma opção e faz a compra sem o usuário presente. Se nada couber no que foi autorizado, ele não compra e devolve a decisão ao usuário.

**Frontend:** `https://<id>.cloudfront.net` *(preencher após o deploy)*

## Sumário

1. [Trilha, problema e tema](#1-trilha-problema-e-tema)
2. [Arquitetura](#2-arquitetura)
3. [Protocolos e meio de pagamento](#3-protocolos-e-meio-de-pagamento)
4. [Modelo de confiança](#4-modelo-de-confiança)
5. [Registros de decisão](#5-registros-de-decisão)
6. [Fluxos e casos de falha](#6-fluxos-e-casos-de-falha)
7. [Deploy](#7-deploy)
8. [Testes](#8-testes)
9. [Limitações e próximos passos](#9-limitações-e-próximos-passos)
10. [Equipe](#10-equipe)

---

## 1. Trilha, problema e tema

**Trilha B: Human Not Present.**

### O problema

Quem toma remédio todos os dias precisa lembrar de recomprá-lo todos os meses. Quando esquece, pode interromper o tratamento. Quando lembra em cima da hora, compra onde der, pelo preço que estiver.

### Para quem

- **Paciente** com medicação de uso contínuo, que quer automatizar a recompra sem perder o controle do gasto.
- **Cuidador** que administra a medicação de um familiar e quer ser avisado de cada compra.

### Por que um agente

Um agendamento comum repete sempre o mesmo pedido. Aqui a situação muda a cada ciclo: o produto habitual pode estar em falta, e pode haver genéricos de outros laboratórios a preços diferentes.

O agente lida com preferências escritas em linguagem natural, como "prefiro manter o mesmo laboratório, mas troco se a diferença for grande". Ele consulta as farmácias, escolhe entre as opções **já permitidas** e explica a escolha. Quando nada serve, explica o motivo ao usuário.

O agente **não decide** o que é equivalente, quanto custa nem se a compra está autorizada. Isso é feito em código.

### Escopo

- Farmácias, catálogo, preços, entrega e pagamento são **simulados**.
- Medicamentos com retenção de receita são **bloqueados pelo backend**.
- O sistema não recomenda tratamento nem altera dosagem.

### Atores

| Ator | Papel |
|---|---|
| **Usuário** | Define as restrições, assina o mandato, recebe recibos, decide exceções e pode revogar a autorização. |
| **Agente Comprador** | Único agente do sistema. Consulta disponibilidade, escolhe uma opção permitida e propõe a compra. |
| **Backend** | Emite e verifica mandatos, guarda catálogo e preços, aplica os limites e executa o pagamento. |
| **Farmácias** | APIs simples, sem agente e sem LLM. Respondem apenas se têm ou não o produto. |
| **Provedor de pagamento simulado** | Aprova ou recusa a cobrança e devolve um comprovante. |

---

## 2. Arquitetura

```mermaid
flowchart LR
  U[Usuário]

  subgraph AWS["AWS · us-east-1"]
    FE[Frontend<br/>S3 + CloudFront]
    COG[Cognito<br/>sem auto cadastro + MFA]
    API[API Gateway]
    MAN[Serviço de Mandatos<br/>Lambda]
    KMS[KMS<br/>assinatura]
    SCH[EventBridge Scheduler]
    INI[Iniciador do ciclo<br/>Lambda]
    AG[Agente Comprador<br/>Strands + AgentCore]
    MCP[Servidor MCP<br/>Lambda]
    COM[Serviço de Compras<br/>Lambda]
    DB[(DynamoDB)]
    PAY[Pagamento simulado<br/>Lambda]
    NOT[Notificações<br/>Lambda + SES]
    FA[API Farmácia Alfa<br/>Lambda]
    FB[API Farmácia Beta<br/>Lambda]
  end

  U --> FE
  FE --> COG
  FE --> API
  API --> MAN
  API --> COM
  MAN --> KMS
  MAN --> DB
  MAN --> SCH
  SCH -->|mandateId e ciclo| INI
  INI --> AG
  AG -->|MCP| MCP
  MCP --> COM
  COM --> DB
  COM -->|verifica e assina| KMS
  COM -->|tem o produto?| FA
  COM -->|tem o produto?| FB
  COM -->|Payment Mandate| PAY
  COM --> NOT
  NOT --> U
```

O agente nunca acessa diretamente as farmácias, o banco ou o pagamento. Tudo passa pelo Serviço de Compras.

### Componentes

| Componente | Responsabilidade |
|---|---|
| **Frontend** | Cadastro, tela de assinatura, histórico, recibos, exceções e revogação. |
| **Cognito** | Login com auto cadastro desabilitado e MFA. |
| **API Gateway** | Entrada do backend, com validação do token do Cognito. |
| **Serviço de Mandatos** | Cria, assina e revoga mandatos, e cria ou remove o agendamento. |
| **EventBridge Scheduler** | Dispara cada ciclo na data definida. |
| **Iniciador do ciclo** | Inicia o agente com uma sessão vinculada a um único mandato e ciclo. |
| **Agente Comprador** | Escolhe entre as opções permitidas usando as ferramentas MCP. |
| **Servidor MCP** | Expõe ao agente um conjunto restrito de ferramentas. |
| **Serviço de Compras** | Filtra opções, consulta farmácias, aplica limites, reserva saldo e paga. |
| **APIs das farmácias** | Informam se o produto está disponível. |
| **Pagamento simulado** | Aprova ou recusa a cobrança, sem repetir cobranças com a mesma chave. |
| **Notificações** | Envia recibos e avisos de exceção. |

### API das farmácias

```http
GET /disponibilidade/{sku}
```

```json
{ "sku": "losartana-50mg-30cp-lab-a", "disponivel": true }
```

A farmácia não informa preço, não negocia e não recebe dados do paciente. Uma resposta fora desse formato, ou a falta de resposta, é tratada como indisponível.

### Ferramentas MCP do agente

| Ferramenta | Argumentos | O que faz |
|---|---|---|
| `listar_opcoes` | nenhum | Devolve as opções que cabem no mandato, com preço apenas para leitura. |
| `consultar_disponibilidade` | `opcaoId` | Pergunta à farmácia se ela tem o produto. |
| `propor_compra` | `opcaoId`, `justificativa` | Pede ao backend que valide e execute a compra. |
| `devolver_ao_usuario` | `motivo` | Encerra o ciclo sem comprar e cria uma exceção. |

O mandato e o ciclo vêm da sessão, e não de argumentos do modelo. Nenhuma ferramenta recebe preço, valor, destinatário ou meio de pagamento.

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
| `Catalogo` | Produto, características, farmácia, preço e frete. |
| `Compras` | Uma compra por mandato e ciclo, com situação e recibo. |
| `Excecoes` | Decisões pendentes do usuário. |

O modelo recebe dados do produto e a preferência do usuário, mas não recebe nome, e-mail ou CPF. Dados de saúde não são gravados em logs.

---

## 3. Protocolos e meio de pagamento

| Protocolo | Usamos? | Justificativa |
|---|---|---|
| **AP2** | Sim, em estilo adaptado | Trata do cenário em que o usuário autoriza antes e não está presente na compra. |
| **MCP** | Sim | Define o conjunto de ferramentas que o agente pode usar. |
| **A2A** | Não | Há apenas um agente. As farmácias são APIs que respondem sim ou não. |
| **x402** | Não | A compra é de varejo, em reais e com baixa frequência. Micropagamento em testnet não ajudaria o público. |
| **ACP** | Não | Nosso foco é a autorização prévia e a execução sem o usuário, e não o checkout dentro de uma conversa. |

### Como usamos os mandatos

1. **Mandato aberto:** assinado com o usuário presente. Define produto, farmácias, limites, recorrência e validade.
2. **Checkout Mandate:** gerado pelo backend a cada compra, com produto, farmácia e preço exatos. Aponta para o mandato aberto.
3. **Payment Mandate:** gerado pelo backend para autorizar a cobrança exata daquele checkout, indicando que o usuário não estava presente.

**Diferença em relação ao AP2:** como a farmácia só informa disponibilidade, ela não assina o checkout. Quem assina é a plataforma, que também mantém os preços. Por isso descrevemos a solução como "no estilo AP2", e não como uma implementação completa.

### Exemplo de mandato aberto

Formato interno simplificado:

```json
{
  "mandateId": "man_001",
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
    "intervaloDias": 30,
    "maxCompras": 12
  },
  "preferencia": "Prefiro o mesmo laboratório, mas troco se a diferença for grande.",
  "validoDe": "2027-01-04T00:00:00Z",
  "validoAte": "2028-01-04T00:00:00Z"
}
```

A assinatura é guardada junto com o documento. A `preferencia` orienta a escolha do agente, mas não amplia nenhuma restrição.

### Meio de pagamento

Cartão **simulado**, representado por um token fictício. O agente não tem acesso ao token. Nenhum dado real de cartão é usado.

---

## 4. Modelo de confiança

### Quem decide o quê

| Decisão | Responsável |
|---|---|
| Produto, limites, farmácias e validade | Usuário, no mandato assinado |
| Preço e destinatário | Catálogo do backend |
| Equivalência entre produtos | Código do backend |
| Disponibilidade | Farmácia |
| Escolha entre opções permitidas | Agente |
| Autorização do pagamento | Código do backend |
| Compra fora das restrições | Usuário, novamente presente |

### Assinatura

O usuário revisa os dados em uma tela preenchida pelo backend, sem texto gerado pelo modelo, e confirma com MFA. Só então o Serviço de Mandatos assina o documento com uma chave do KMS. O agente não tem permissão para usar essa chave.

### Verificações antes do pagamento

Quando o agente propõe uma compra, o backend busca novamente todos os dados e verifica:

1. A assinatura do mandato é válida.
2. O mandato está ativo e dentro da validade.
3. A farmácia está na lista autorizada.
4. Princípio ativo, dosagem, forma e quantidade são iguais aos autorizados, e a regra de genérico é respeitada.
5. O produto não exige retenção de receita.
6. Preço e frete, lidos do catálogo, cabem no limite por compra.
7. A farmácia confirma a disponibilidade em uma nova consulta.
8. O ciclo ainda não tem compra, e o total e o número de compras continuam dentro do limite.

A etapa 8 e a reserva do saldo acontecem em **uma única transação** do DynamoDB, que também confere se o mandato continua ativo. Assim, duas execuções simultâneas não gastam o mesmo saldo.

A chave `mandateId#ciclo` identifica a compra e também é enviada ao provedor. Se a chamada se repetir, o resultado anterior é devolvido, sem nova cobrança.

- **Pagamento recusado:** a reserva é desfeita e o usuário é avisado.
- **Resultado desconhecido, como em um timeout:** a reserva é mantida até a consulta ao provedor confirmar o resultado.

### Se o agente for manipulado

O pior que ele consegue fazer é escolher uma opção menos vantajosa, mas ainda permitida, ou não comprar. Ele não consegue alterar valores, trocar o destinatário, usar outro mandato ou pagar duas vezes.

### Revogação

O usuário pode revogar a qualquer momento. O mandato é marcado como revogado, o que bloqueia novas reservas imediatamente, e o agendamento é removido. Uma compra já enviada para pagamento aparece no histórico e não é desfeita pela revogação.

---

## 5. Registros de decisão

### ADR-001: farmácias como APIs simples, sem agentes nem A2A

- **Contexto:** a Trilha B não exige um agente vendedor. Da farmácia, precisamos apenas saber se há estoque.
- **Decisão:** usar uma API que responde se o produto está disponível.
- **Consequências:** menos componentes, custo e pontos de falha. Em troca, não há negociação nem descoberta automática de farmácias: novas lojas são cadastradas no backend.

### ADR-002: preços no catálogo do backend

- **Contexto:** a farmácia não informa preço, e o modelo não pode definir valores.
- **Decisão:** manter preço e frete por farmácia em um catálogo no backend.
- **Consequências:** o valor tem origem única e controlada. Em troca, a plataforma responde pela atualização dos preços, e a farmácia não os confirma por assinatura.

### ADR-003: mandatos no estilo AP2, assinados com KMS

- **Contexto:** a compra acontece sem o usuário, e uma conversa não vale como autorização.
- **Decisão:** exigir confirmação com MFA e assinar o mandato com uma chave da plataforma.
- **Consequências:** alterações no documento são detectadas. Em troca, o usuário precisa confiar na plataforma, pois a chave não é dele.

### ADR-004: equivalência verificada em código

- **Contexto:** trocar a dosagem por engano é um risco à saúde.
- **Decisão:** comparar campos estruturados do catálogo, sem interpretação do modelo.
- **Consequências:** a regra é previsível e testável. Em troca, um cadastro incompleto pode impedir uma compra válida.

### ADR-005: DynamoDB com transações

- **Contexto:** gatilhos repetidos ou simultâneos não podem gerar gasto duplo.
- **Decisão:** reservar saldo e registrar a compra em uma transação condicional.
- **Consequências:** limite e não duplicidade são garantidos no banco. Em troca, é preciso tratar conflitos e reservas pendentes.

---

## 6. Fluxos e casos de falha

### Compra bem-sucedida

1. O usuário cadastra o remédio, define os limites e assina o mandato com MFA.
2. O EventBridge dispara o ciclo na data definida.
3. O agente lista as opções permitidas.
4. A Farmácia Alfa responde que não tem o produto. A Beta responde que tem.
5. O agente propõe a compra na Beta.
6. O backend refaz as verificações, reserva o saldo e gera os mandatos da compra.
7. O provedor simulado aprova o pagamento.
8. O usuário recebe o recibo, com o motivo da escolha.

### Falhas demonstradas

| # | Cenário | Resultado |
|---|---|---|
| F1 | Preço acima do limite | Não compra. O usuário pode aprovar ou recusar. |
| F2 | Nenhuma farmácia tem o produto | Não compra e avisa o usuário. |
| F3 | Só há outra dosagem | A opção é bloqueada, sem possibilidade de aprovação. |
| F4 | Mandato revogado ou vencido | Nenhuma cobrança. |
| F5 | Mesmo gatilho recebido duas vezes | Uma única cobrança. |
| F6 | Limite total atingido | Não compra e sugere criar um novo mandato. |
| F7 | Pagamento recusado | A reserva é desfeita e o usuário é avisado. |
| F8 | Agente manipulado tenta uma opção não permitida | O backend rejeita a proposta. |
| F9 | Produto exige retenção de receita | Bloqueado antes do pagamento. |

### Aprovação de uma exceção

O usuário vê o produto, a farmácia e o valor exatos e confirma com MFA. O backend cria um mandato de uso único para aquela compra, sem alterar o original. Se o preço mudar, é preciso aprovar de novo. A exceção usa a mesma chave de ciclo, o que impede duas compras no mesmo período.

---

## 7. Deploy

### Pré-requisitos

- Conta AWS com acesso ao modelo escolhido no Amazon Bedrock, em `us-east-1`
- AWS CLI v2 configurada
- Node.js 22.22.2 ou mais recente da linha 22, e Python 3.12
- AWS CDK v2, instalado pelo `npm ci` em `infra/`
- Remetente verificado no Amazon SES; no modo sandbox, também os destinatários

### Passos

> Comandos planejados. Ajustar quando a estrutura do repositório estiver pronta.

```bash
git clone https://github.com/Vinicius-lj/pagamentos-agenticos-farmacia.git
cd pagamentos-agenticos-farmacia

cd infra
npm ci
npx cdk bootstrap aws://<ACCOUNT_ID>/us-east-1
npx cdk deploy --all

cd ../frontend
npm ci
npm run build
npm run deploy

cd ..
python scripts/popular_catalogo.py
python scripts/criar_usuario_demo.py --email <email>
```

Usuários são criados apenas por um administrador. Segredos ficam no AWS Secrets Manager, nunca no repositório.

### Remoção após a avaliação

```bash
cd infra
npx cdk destroy --all
```

Conferir no console se restaram buckets, tabelas, logs ou chaves KMS.

---

## 8. Testes

```bash
cd backend
pip install -r requirements-dev.txt
pytest

cd ../frontend
npm test
```

Testes planejados para as regras críticas. Por enquanto, existe apenas `test_saude.py`.

| Arquivo | O que verifica |
|---|---|
| `test_mandato.py` | Assinatura, adulteração, validade e revogação. |
| `test_equivalencia.py` | Princípio ativo, dosagem, forma, quantidade, genérico e retenção de receita. |
| `test_limites.py` | Limite por compra, limite total e número de compras. |
| `test_nao_duplicidade.py` | Chamadas repetidas e simultâneas geram uma única cobrança. |
| `test_pagamento.py` | Aprovação, recusa, timeout e devolução da reserva. |
| `test_farmacias.py` | Disponível, indisponível, sem resposta e resposta inválida. |
| `test_ferramentas_mcp.py` | Nenhuma ferramenta aceita valor, destinatário ou mandato. |
| `test_agente_manipulado.py` | Propostas fora das restrições são rejeitadas. |
| `test_excecao.py` | Aprovação vale uma vez e somente para o valor exibido. |

### Integração contínua

O workflow [`ci.yml`](.github/workflows/ci.yml) roda no GitHub Actions em cada PR para a `main` e a cada atualização da `main`.

| Verificação | O que faz |
|---|---|
| **Backend** | Roda os testes com `pytest`. |
| **Frontend** | Roda os testes e gera o build. |
| **Infraestrutura** | Confere os tipos e roda `cdk synth` para encontrar erros antes do deploy. |
| **Segredos** | Procura credenciais no histórico do Git com o Gitleaks. |

Para entrar na `main`, um PR precisa das quatro verificações aprovadas e da revisão de outra pessoa da equipe.

O CI não acessa a conta AWS. O deploy é manual, para que um merge não altere a aplicação durante a avaliação.

---

## 9. Limitações e próximos passos

### Limitações conhecidas

- A disponibilidade pode mudar entre a consulta e o pagamento, pois a farmácia não reserva o produto.
- Os preços dependem da atualização do catálogo pela plataforma.
- A plataforma, e não o usuário ou a farmácia, assina os mandatos.
- O envio do pedido à farmácia e a entrega são simulados no histórico da plataforma.
- O intervalo é fixo e não acompanha o consumo real.

### Com mais tempo

- Assinatura com passkey do próprio usuário.
- Reserva de estoque e confirmação de preço pela farmácia.
- Data de compra calculada pela quantidade de comprimidos restantes.
- Perfil de cuidador com mais de um paciente.
- Validação de receita digital.

---

## 10. Equipe

| Frente | Responsabilidades | Integrante |
|---|---|---|
| **1. Mandatos e infraestrutura** | CDK, Cognito, API, KMS, agendamento e revogação | ... |
| **2. Regras de compra** | Verificações, equivalência, limites, reserva e não duplicidade | ... |
| **3. Agente e integrações** | Agente, MCP, farmácias, catálogo, pagamento simulado e notificações | ... |
| **4. Frontend e demonstração** | Telas, recibos, exceções e roteiro da demo | ... |
