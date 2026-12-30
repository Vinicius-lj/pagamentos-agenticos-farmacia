import assert from "node:assert/strict";
import { test } from "node:test";
import { App } from "aws-cdk-lib";
import { Template } from "aws-cdk-lib/assertions";
import { ContinuoStack } from "../lib/continuo-stack.js";

type Declaracao = { Action: string | string[]; Resource: unknown };

const modelo = Template.fromStack(new ContinuoStack(new App(), "Teste"));

/** Papéis que podem assinar com a chave, lidos do modelo que vai para a AWS. */
function quemAssinaCom(chave: string): string[] {
  const papeis = Object.values(modelo.findResources("AWS::IAM::Policy")).flatMap((politica) => {
    const declaracoes: Declaracao[] = politica.Properties.PolicyDocument.Statement;
    const assina = declaracoes.some(
      ({ Action, Resource }) =>
        [Action].flat().some((acao) => ["kms:Sign", "kms:*", "*"].includes(acao)) &&
        (JSON.stringify(Resource).includes(`"Chaves${chave}`) || Resource === "*"),
    );
    return assina ? politica.Properties.Roles.map((papel: { Ref: string }) => papel.Ref) : [];
  });
  return papeis.map((papel) => papel.replace(/ServiceRole.*/, "")).sort();
}

test("só o Serviço de Compras paga e fecha mandatos", () => {
  assert.deepEqual(quemAssinaCom("Carteira"), ["ComprasServico"]);
  assert.deepEqual(quemAssinaCom("Agente"), ["ComprasServico"]);
});

test("quem compra não consegue assinar a autorização do paciente", () => {
  // Quando o Serviço de Mandatos existir, ele deve ser o único da lista.
  assert.deepEqual(quemAssinaCom("Plataforma"), []);
});

test("recibos são assinados pelo Serviço de Compras e pelo Reconciliador", () => {
  assert.deepEqual(quemAssinaCom("Farmacia"), ["ComprasReconciliador", "ComprasServico"]);
});

test("cada finalidade tem a sua chave", () => {
  modelo.resourceCountIs("AWS::KMS::Key", 4);
});
