import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { CfnOutput, Duration } from "aws-cdk-lib";
import type { ITable } from "aws-cdk-lib/aws-dynamodb";
import { Rule, Schedule } from "aws-cdk-lib/aws-events";
import { LambdaFunction } from "aws-cdk-lib/aws-events-targets";
import type { IKey } from "aws-cdk-lib/aws-kms";
import { Code, Function, type IFunction, Runtime } from "aws-cdk-lib/aws-lambda";
import { Construct } from "constructs";

const pacote = fileURLToPath(new URL("../.pacotes/compras", import.meta.url));

export interface ComprasProps {
  /** Chaves de cada tabela em docs/regras-e-pagamento.md. */
  tabelas: Record<
    "mandatos" | "produtos" | "farmacias" | "estoques" | "compras" | "excecoes" | "eventos",
    ITable
  >;
  /** Todas SIGN_VERIFY. A carteira é ECC_SECG_P256K1, e as outras são ECC_NIST_P256. */
  chaves: Record<"plataforma" | "agente" | "farmacia" | "carteira", IKey>;
  rpcUrl?: string;
}

/** Frente 2: Serviço de Compras e Reconciliador. Só o primeiro pode pagar. */
export class Compras extends Construct {
  readonly servico: Function;
  readonly reconciliador: Function;

  /** Falso enquanto `scripts/empacotar_compras.py` não for executado. */
  static pacotePronto(): boolean {
    return existsSync(pacote);
  }

  constructor(scope: Construct, id: string, props: ComprasProps) {
    super(scope, id);
    const { tabelas, chaves } = props;
    if (!Compras.pacotePronto()) {
      throw new Error("Rode `python scripts/empacotar_compras.py` antes do deploy.");
    }

    const environment: Record<string, string> = {
      RPC_URL: props.rpcUrl ?? "https://sepolia.base.org",
    };
    for (const [nome, tabela] of Object.entries(tabelas)) {
      environment[`TABELA_${nome.toUpperCase()}`] = tabela.tableName;
    }
    for (const [nome, chave] of Object.entries(chaves)) {
      environment[`CHAVE_${nome.toUpperCase()}_ID`] = chave.keyId;
    }

    const criarFuncao = (nome: string, handler: string) =>
      new Function(this, nome, {
        runtime: Runtime.PYTHON_3_12,
        memorySize: 1024,
        code: Code.fromAsset(pacote, { exclude: ["**/__pycache__"] }),
        handler: `continuo.compras.handler.${handler}`,
        environment,
        timeout: Duration.minutes(1),
      });
    this.servico = criarFuncao("Servico", "handler");
    this.reconciliador = criarFuncao("Reconciliador", "reconciliar");
    new CfnOutput(this, "Funcao", { value: this.servico.functionName });

    for (const funcao of [this.servico, this.reconciliador]) {
      const { mandatos, compras, estoques, excecoes, eventos, farmacias } = tabelas;
      for (const tabela of [mandatos, compras, estoques, excecoes, eventos]) {
        tabela.grantReadWriteData(funcao);
      }
      farmacias.grantReadData(funcao);
      // Conferir uma assinatura só exige a chave pública.
      chaves.plataforma.grant(funcao, "kms:GetPublicKey");
      chaves.agente.grant(funcao, "kms:GetPublicKey");
      // O Reconciliador também emite recibos.
      chaves.farmacia.grant(funcao, "kms:GetPublicKey", "kms:Sign");
    }
    tabelas.produtos.grantReadData(this.servico);
    chaves.agente.grant(this.servico, "kms:Sign");
    chaves.carteira.grant(this.servico, "kms:GetPublicKey", "kms:Sign");

    new Rule(this, "ACadaMinuto", {
      schedule: Schedule.rate(Duration.minutes(1)),
      targets: [new LambdaFunction(this.reconciliador)],
    });
  }

  /** Permite retomar um ciclo que o agente decidiu esperar. */
  retomarCom(iniciador: IFunction): void {
    this.reconciliador.addEnvironment("FUNCAO_INICIADOR", iniciador.functionName);
    iniciador.grantInvoke(this.reconciliador);
  }
}
