import assert from "node:assert/strict";
import { test } from "node:test";
import { App } from "aws-cdk-lib";
import { Template } from "aws-cdk-lib/assertions";
import { ContinuoStack } from "../lib/continuo-stack.js";

const modelo = Template.fromStack(new ContinuoStack(new App({ context: { modeloAgente: "teste" } }), "Teste"));

test("ninguém cria a própria conta, e o segundo fator é obrigatório", () => {
  modelo.hasResourceProperties("AWS::Cognito::UserPool", {
    AdminCreateUserConfig: { AllowAdminCreateUserOnly: true },
    MfaConfiguration: "ON",
    EnabledMfas: ["SOFTWARE_TOKEN_MFA"],
  });
});

test("só estas rotas dispensam identificação", () => {
  const abertas = Object.values(modelo.findResources("AWS::ApiGatewayV2::Route"))
    .filter(({ Properties }) => (Properties.AuthorizationType ?? "NONE") === "NONE")
    .map(({ Properties }) => Properties.RouteKey);

  // As ofertas são públicas nas duas farmácias, como em um fornecedor externo.
  assert.deepEqual(abertas.sort(), ["GET /ofertas/{sku}", "GET /ofertas/{sku}", "GET /saude"]);
});
