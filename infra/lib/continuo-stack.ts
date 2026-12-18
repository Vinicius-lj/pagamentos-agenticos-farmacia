import { fileURLToPath } from "node:url";
import { CfnOutput, Stack, type StackProps } from "aws-cdk-lib";
import { HttpApi, HttpMethod } from "aws-cdk-lib/aws-apigatewayv2";
import { HttpLambdaIntegration } from "aws-cdk-lib/aws-apigatewayv2-integrations";
import { Code, Function, Runtime } from "aws-cdk-lib/aws-lambda";
import type { Construct } from "constructs";

const codigoBackend = fileURLToPath(new URL("../../backend/src", import.meta.url));

export class ContinuoStack extends Stack {
  constructor(scope: Construct, id: string, props?: StackProps) {
    super(scope, id, props);

    const saude = new Function(this, "Saude", {
      runtime: Runtime.PYTHON_3_12,
      handler: "continuo.saude.handler",
      code: Code.fromAsset(codigoBackend, { exclude: ["**/__pycache__"] }),
    });

    // Única rota pública. As demais devem exigir o authorizer do Cognito.
    const api = new HttpApi(this, "Api");
    api.addRoutes({
      path: "/saude",
      methods: [HttpMethod.GET],
      integration: new HttpLambdaIntegration("SaudeIntegracao", saude),
    });

    new CfnOutput(this, "ApiUrl", { value: api.apiEndpoint });
  }
}
