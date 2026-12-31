import { test } from "node:test";
import { App } from "aws-cdk-lib";
import { Match, Template } from "aws-cdk-lib/assertions";
import { ContinuoStack } from "../lib/continuo-stack.js";

const modelo = Template.fromStack(
  new ContinuoStack(new App({ context: { modeloAgente: "teste" } }), "Teste"),
);

test("o site envia os cabeçalhos de segurança e atende às rotas do React", () => {
  modelo.hasResourceProperties("AWS::Amplify::App", {
    CustomHeaders: Match.stringLikeRegexp("frame-ancestors 'none'"),
    CustomRules: [{ Source: "</^[^.]+$/>", Target: "/index.html", Status: "200" }],
  });
});

test("a API aceita chamadas só do site publicado e do desenvolvimento local", () => {
  modelo.hasResourceProperties("AWS::ApiGatewayV2::Api", {
    CorsConfiguration: { AllowOrigins: [Match.objectLike({ "Fn::Join": Match.anyValue() }), "http://localhost:5173"] },
  });
});
