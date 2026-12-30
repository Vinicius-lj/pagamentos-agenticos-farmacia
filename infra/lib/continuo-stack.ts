import { fileURLToPath } from "node:url";
import { CfnOutput, Stack, type StackProps } from "aws-cdk-lib";
import { HttpApi, HttpMethod } from "aws-cdk-lib/aws-apigatewayv2";
import { HttpLambdaIntegration } from "aws-cdk-lib/aws-apigatewayv2-integrations";
import { Code, Function, Runtime } from "aws-cdk-lib/aws-lambda";
import type { Construct } from "constructs";
import { AgenteEFarmacias } from "./agente-e-farmacias.js";
import { Chaves } from "./chaves.js";
import { Compras } from "./compras.js";
import { Dados } from "./dados.js";

const codigoBackend = fileURLToPath(new URL("../../backend/src", import.meta.url));

export class ContinuoStack extends Stack {
  constructor(scope: Construct, id: string, props?: StackProps) {
    super(scope, id, props);

    const codigo = Code.fromAsset(codigoBackend, { exclude: ["**/__pycache__"] });

    const saude = new Function(this, "Saude", {
      runtime: Runtime.PYTHON_3_12,
      handler: "continuo.saude.handler",
      code: codigo,
    });

    // Única rota pública. As demais devem exigir o authorizer do Cognito.
    const api = new HttpApi(this, "Api");
    api.addRoutes({
      path: "/saude",
      methods: [HttpMethod.GET],
      integration: new HttpLambdaIntegration("SaudeIntegracao", saude),
    });

    const { tabelas } = new Dados(this, "Dados");
    const { chaves } = new Chaves(this, "Chaves");

    const compras = new Compras(this, "Compras", { tabelas, chaves });
    const frente3 = new AgenteEFarmacias(this, "Frente3", {
      codigo,
      compras: compras.servico,
      reconciliador: compras.reconciliador,
    });
    if (frente3.iniciador) compras.retomarCom(frente3.iniciador);

    new CfnOutput(this, "ApiUrl", { value: api.apiEndpoint });
  }
}
