import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { Annotations, CfnOutput, Duration, RemovalPolicy, Stack } from "aws-cdk-lib";
import { HttpApi, HttpMethod, HttpStage } from "aws-cdk-lib/aws-apigatewayv2";
import { HttpIamAuthorizer } from "aws-cdk-lib/aws-apigatewayv2-authorizers";
import { HttpLambdaIntegration } from "aws-cdk-lib/aws-apigatewayv2-integrations";
import { CfnRuntime } from "aws-cdk-lib/aws-bedrockagentcore";
import { AttributeType, BillingMode, Table } from "aws-cdk-lib/aws-dynamodb";
import { Effect, PolicyStatement, Role, ServicePrincipal } from "aws-cdk-lib/aws-iam";
import { type Code, Function, type IFunction, Runtime } from "aws-cdk-lib/aws-lambda";
import { Asset } from "aws-cdk-lib/aws-s3-assets";
import { Construct } from "constructs";

const pacoteAgente = fileURLToPath(new URL("../.pacotes/agente", import.meta.url));

const farmacias = [
  { nome: "Alfa", id: "farmacia-alfa" },
  { nome: "Beta", id: "farmacia-beta" },
];

export interface AgenteEFarmaciasProps {
  codigo: Code;
  /** Serviço de Compras da frente 2. Sem ele, usa o simulado, que não paga nada. */
  compras?: IFunction;
  /** Também consulta pedidos e repete o aviso de pagamento às farmácias. */
  reconciliador?: IFunction;
}

/** Frente 3: farmácias de referência, servidor MCP e Agente Comprador. */
export class AgenteEFarmacias extends Construct {
  /** Chamado pelo agendamento ou pela API, sempre de forma assíncrona. */
  readonly iniciador?: IFunction;

  constructor(scope: Construct, id: string, props: AgenteEFarmaciasProps) {
    super(scope, id);

    for (const { nome, id } of farmacias) this.criarFarmacia(nome, id, props);

    const sessoes = this.criarTabela("Sessoes");
    const compras =
      props.compras ??
      this.criarFuncao("ComprasSimuladas", props.codigo, "continuo.simulado.compras.handler");

    const mcp = this.criarFuncao("ServidorMcp", props.codigo, "continuo.ferramentas.servidor.handler", {
      TABELA_SESSOES: sessoes.tableName,
      FUNCAO_COMPRAS: compras.functionName,
    });
    sessoes.grantReadWriteData(mcp);
    compras.grantInvoke(mcp);

    const apiMcp = this.criarApi("ApiMcp");
    // Só o papel do agente pode chamar, além de precisar do token da sessão.
    const [rota] = apiMcp.addRoutes({
      path: "/mcp",
      methods: [HttpMethod.POST],
      integration: new HttpLambdaIntegration("McpIntegracao", mcp),
      authorizer: new HttpIamAuthorizer(),
    });

    if (!existsSync(pacoteAgente)) {
      Annotations.of(this).addWarningV2(
        "continuo:agente-sem-pacote",
        "O agente ficou de fora. Rode `python scripts/empacotar_agente.py` antes do deploy.",
      );
      return;
    }

    const { account, region } = Stack.of(this);
    const modelo: string | undefined = this.node.tryGetContext("modeloAgente");
    if (!modelo) throw new Error("Informe o modelo do Bedrock com -c modeloAgente=<id>");

    const papel = new Role(this, "PapelDoAgente", {
      assumedBy: new ServicePrincipal("bedrock-agentcore.amazonaws.com", {
        conditions: { StringEquals: { "aws:SourceAccount": account } },
      }),
    });
    const pacote = new Asset(this, "PacoteDoAgente", { path: pacoteAgente });
    pacote.grantRead(papel);
    rota.grantInvoke(papel);
    papel.addToPolicy(
      new PolicyStatement({
        actions: ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
        resources: [
          // Um perfil de inferência, como us.<modelo>, também exige acesso ao modelo de base.
          `arn:aws:bedrock:*::foundation-model/${modelo.replace(/^(us|global)\./, "")}`,
          `arn:aws:bedrock:${region}:${account}:inference-profile/${modelo}`,
        ],
      }),
    );
    papel.addToPolicy(
      new PolicyStatement({
        actions: [
          "logs:CreateLogGroup",
          "logs:CreateLogStream",
          "logs:DescribeLogGroups",
          "logs:DescribeLogStreams",
          "logs:PutLogEvents",
        ],
        resources: [`arn:aws:logs:${region}:${account}:log-group:/aws/bedrock-agentcore/runtimes/*`],
      }),
    );

    const agente = new CfnRuntime(this, "Agente", {
      agentRuntimeName: "continuo_comprador",
      roleArn: papel.roleArn,
      networkConfiguration: { networkMode: "PUBLIC" },
      agentRuntimeArtifact: {
        codeConfiguration: {
          code: { s3: { bucket: pacote.s3BucketName, prefix: pacote.s3ObjectKey } },
          entryPoint: ["main.py"],
          runtime: "PYTHON_3_12",
        },
      },
      environmentVariables: { MCP_URL: `${apiMcp.apiEndpoint}/mcp`, MODELO_ID: modelo },
    });
    // O AgentCore confere as permissões ao criar o runtime.
    agente.node.addDependency(papel);

    const iniciador = this.criarFuncao(
      "Iniciador",
      props.codigo,
      "continuo.agente.iniciador.handler",
      { TABELA_SESSOES: sessoes.tableName, AGENTE_ARN: agente.attrAgentRuntimeArn },
      Duration.minutes(5),
    );
    sessoes.grantWriteData(iniciador);
    iniciador.addToRolePolicy(
      new PolicyStatement({
        effect: Effect.ALLOW,
        actions: ["bedrock-agentcore:InvokeAgentRuntime"],
        resources: [agente.attrAgentRuntimeArn, `${agente.attrAgentRuntimeArn}/*`],
      }),
    );
    this.iniciador = iniciador;
    new CfnOutput(this, "FuncaoIniciador", { value: iniciador.functionName });
  }

  private criarFarmacia(nome: string, id: string, { codigo, compras, reconciliador }: AgenteEFarmaciasProps) {
    const tabela = this.criarTabela(`Farmacia${nome}`);
    const funcao = this.criarFuncao(
      `ApiFarmacia${nome}Funcao`,
      codigo,
      "continuo.farmacias.api.handler",
      { LOJA_ID: id, TABELA: tabela.tableName },
    );
    tabela.grantReadWriteData(funcao);

    const api = this.criarApi(`ApiFarmacia${nome}`);
    const integration = new HttpLambdaIntegration(`Farmacia${nome}Integracao`, funcao);
    api.addRoutes({ path: "/ofertas/{sku}", methods: [HttpMethod.GET], integration });
    // A farmácia confia no aviso de pagamento, por isso só a plataforma chega aos pedidos.
    for (const [path, metodo] of [
      ["/pedidos", HttpMethod.POST],
      ["/pedidos/{referencia}", HttpMethod.GET],
      ["/pedidos/{referencia}/pagamento", HttpMethod.POST],
    ] as const) {
      const [rota] = api.addRoutes({
        path,
        methods: [metodo],
        integration,
        authorizer: new HttpIamAuthorizer(),
      });
      if (compras) rota.grantInvoke(compras);
      if (reconciliador) rota.grantInvoke(reconciliador);
    }
    new CfnOutput(this, `UrlFarmacia${nome}`, { value: api.apiEndpoint });
    new CfnOutput(this, `TabelaFarmacia${nome}`, { value: tabela.tableName });
  }

  /** As ofertas são públicas, como em um fornecedor externo, por isso o limite de chamadas. */
  private criarApi(id: string) {
    const api = new HttpApi(this, id, { createDefaultStage: false });
    new HttpStage(this, `${id}Estagio`, {
      httpApi: api,
      stageName: "$default",
      autoDeploy: true,
      throttle: { rateLimit: 10, burstLimit: 20 },
    });
    return api;
  }

  private criarTabela(id: string) {
    return new Table(this, id, {
      partitionKey: { name: "pk", type: AttributeType.STRING },
      billingMode: BillingMode.PAY_PER_REQUEST,
      timeToLiveAttribute: "expiraEm",
      removalPolicy: RemovalPolicy.DESTROY,
    });
  }

  private criarFuncao(
    id: string,
    code: Code,
    handler: string,
    environment: Record<string, string> = {},
    timeout = Duration.seconds(28),
  ) {
    return new Function(this, id, {
      runtime: Runtime.PYTHON_3_12,
      memorySize: 256,
      code,
      handler,
      environment,
      timeout,
    });
  }
}
