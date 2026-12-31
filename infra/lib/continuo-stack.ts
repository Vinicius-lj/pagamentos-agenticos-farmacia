import { fileURLToPath } from "node:url";
import { CfnOutput, Stack, type StackProps } from "aws-cdk-lib";
import { CorsHttpMethod, HttpApi, HttpMethod } from "aws-cdk-lib/aws-apigatewayv2";
import { HttpLambdaIntegration } from "aws-cdk-lib/aws-apigatewayv2-integrations";
import { Code, Function, Runtime } from "aws-cdk-lib/aws-lambda";
import type { Construct } from "constructs";
import { AgenteEFarmacias } from "./agente-e-farmacias.js";
import { Chaves } from "./chaves.js";
import { Compras } from "./compras.js";
import { Dados } from "./dados.js";
import { Login } from "./login.js";
import { Mandatos } from "./mandatos.js";
import { Site } from "./site.js";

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

    const site = new Site(this, "Site");
    const { autorizador } = new Login(this, "Login");
    const identidade = new Function(this, "Identidade", {
      runtime: Runtime.PYTHON_3_12,
      handler: "continuo.identidade.handler",
      code: codigo,
    });

    const api = new HttpApi(this, "Api", {
      corsPreflight: {
        // O site publicado e o desenvolvimento local.
        allowOrigins: [site.url, "http://localhost:5173"],
        allowMethods: [CorsHttpMethod.GET, CorsHttpMethod.POST],
        allowHeaders: ["authorization", "content-type"],
      },
    });
    // Única rota pública. As demais exigem o token do Cognito.
    api.addRoutes({
      path: "/saude",
      methods: [HttpMethod.GET],
      integration: new HttpLambdaIntegration("SaudeIntegracao", saude),
    });
    api.addRoutes({
      path: "/eu",
      methods: [HttpMethod.GET],
      integration: new HttpLambdaIntegration("IdentidadeIntegracao", identidade),
      authorizer: autorizador,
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

    const mandatos = new Mandatos(this, "Mandatos", {
      tabelas,
      chaves,
      compras: compras.servico,
      iniciador: frente3.iniciador,
    });
    mandatos.publicarEm(api, autorizador);

    const indicadores = new Function(this, "Indicadores", {
      runtime: Runtime.PYTHON_3_12,
      handler: "continuo.indicadores.handler.handler",
      code: codigo,
    });
    api.addRoutes({
      path: "/operadora/indicadores",
      methods: [HttpMethod.GET],
      integration: new HttpLambdaIntegration("IndicadoresIntegracao", indicadores),
      authorizer: autorizador,
    });

    new CfnOutput(this, "ApiUrl", { value: api.apiEndpoint });
  }
}
