import { fileURLToPath } from "node:url";
import { Duration } from "aws-cdk-lib";
import { type HttpApi, HttpMethod, type IHttpRouteAuthorizer } from "aws-cdk-lib/aws-apigatewayv2";
import { HttpLambdaIntegration } from "aws-cdk-lib/aws-apigatewayv2-integrations";
import type { ITable } from "aws-cdk-lib/aws-dynamodb";
import { Rule, Schedule } from "aws-cdk-lib/aws-events";
import { LambdaFunction } from "aws-cdk-lib/aws-events-targets";
import type { IKey } from "aws-cdk-lib/aws-kms";
import { Code, Function, type IFunction, Runtime } from "aws-cdk-lib/aws-lambda";
import { Construct } from "constructs";
import type { ComprasProps } from "./compras.js";

// O mesmo pacote do Serviço de Compras, que já traz o SDK do AP2.
const pacote = fileURLToPath(new URL("../.pacotes/compras", import.meta.url));

export interface MandatosProps {
  tabelas: Record<keyof ComprasProps["tabelas"], ITable>;
  chaves: Pick<ComprasProps["chaves"], "plataforma" | "agente">;
  compras: IFunction;
  /** Ausente enquanto o agente não for publicado. */
  iniciador?: IFunction;
}

/** Frente 1: rotas do paciente. É o único que assina com a chave da plataforma. */
export class Mandatos extends Construct {
  private readonly servico: Function;

  constructor(scope: Construct, id: string, { tabelas, chaves, compras, iniciador }: MandatosProps) {
    super(scope, id);

    const environment: Record<string, string> = {
      CHAVE_PLATAFORMA_ID: chaves.plataforma.keyId,
      CHAVE_AGENTE_ID: chaves.agente.keyId,
      FUNCAO_COMPRAS: compras.functionName,
      ...(iniciador && { FUNCAO_INICIADOR: iniciador.functionName }),
    };
    for (const [nome, tabela] of Object.entries(tabelas)) {
      environment[`TABELA_${nome.toUpperCase()}`] = tabela.tableName;
    }
    const criarFuncao = (nome: string, handler: string, timeout: Duration) => {
      const funcao = new Function(this, nome, {
        runtime: Runtime.PYTHON_3_12,
        memorySize: 1024,
        code: Code.fromAsset(pacote, { exclude: ["**/__pycache__"] }),
        handler: `continuo.mandatos.handler.${handler}`,
        environment,
        timeout,
      });
      for (const tabela of Object.values(tabelas)) tabela.grantReadData(funcao);
      // As duas chaves públicas são lidas ao iniciar.
      for (const chave of [chaves.plataforma, chaves.agente]) chave.grant(funcao, "kms:GetPublicKey");
      return funcao;
    };

    // O API Gateway espera no máximo 30 segundos.
    this.servico = criarFuncao("Servico", "handler", Duration.seconds(28));
    chaves.plataforma.grant(this.servico, "kms:Sign");
    for (const tabela of [tabelas.mandatos, tabelas.excecoes]) {
      tabela.grant(this.servico, "dynamodb:PutItem", "dynamodb:UpdateItem");
    }
    // Sem permissão de alterar ou apagar o histórico.
    for (const tabela of [tabelas.estoques, tabelas.eventos]) {
      tabela.grant(this.servico, "dynamodb:PutItem");
    }
    compras.grantInvoke(this.servico);
    iniciador?.grantInvoke(this.servico);

    const agendador = criarFuncao("Agendador", "agendar", Duration.minutes(1));
    tabelas.mandatos.grant(agendador, "dynamodb:UpdateItem");
    new Rule(this, "ACadaHora", {
      schedule: Schedule.rate(Duration.hours(1)),
      targets: [new LambdaFunction(agendador)],
    });
  }

  publicarEm(api: HttpApi, authorizer: IHttpRouteAuthorizer): void {
    const integration = new HttpLambdaIntegration("MandatosIntegracao", this.servico);
    for (const [metodo, path] of [
      [HttpMethod.GET, "/catalogo"],
      [HttpMethod.GET, "/painel"],
      [HttpMethod.POST, "/mandatos"],
      [HttpMethod.POST, "/mandatos/{mandateId}/assinatura"],
      [HttpMethod.POST, "/mandatos/{mandateId}/revogacao"],
      [HttpMethod.POST, "/mandatos/{mandateId}/mensagens"],
      [HttpMethod.GET, "/mandatos/{mandateId}/compras/{ciclo}"],
      [HttpMethod.POST, "/excecoes/revisao"],
      [HttpMethod.POST, "/excecoes/aprovacao"],
      [HttpMethod.POST, "/excecoes/recusa"],
    ] as const) {
      api.addRoutes({ path, methods: [metodo], integration, authorizer });
    }
  }
}
