import { CfnOutput, RemovalPolicy } from "aws-cdk-lib";
import { AttributeType, BillingMode, Table } from "aws-cdk-lib/aws-dynamodb";
import { Construct } from "constructs";

/** Frente 1: tabelas usadas pelas outras frentes. */
export class Dados extends Construct {
  readonly tabelas = {
    mandatos: this.criarTabela("Mandatos", "mandateId"),
    // O mesmo mandato gera várias compras, uma por ciclo.
    compras: this.criarTabela("Compras", "mandateId", "ciclo"),
    produtos: this.criarTabela("Produtos", "sku"),
    farmacias: this.criarTabela("Farmacias", "farmaciaId"),
    estoques: this.criarTabela("Estoques", "mandateId"),
    excecoes: this.criarTabela("Excecoes", "excecaoId"),
    // Histórico de cada tarefa, em ordem de acontecimento.
    eventos: this.criarTabela("Eventos", "taskId", "ordem"),
  };

  constructor(scope: Construct, id: string) {
    super(scope, id);
    // Permite listar só o que é de um paciente, sem ler a tabela inteira.
    for (const tabela of [this.tabelas.mandatos, this.tabelas.excecoes]) {
      tabela.addGlobalSecondaryIndex({
        indexName: "porUsuario",
        partitionKey: { name: "userId", type: AttributeType.STRING },
      });
    }
  }

  private criarTabela(nome: string, particao: string, ordenacao?: string) {
    const tabela = new Table(this, nome, {
      partitionKey: { name: particao, type: AttributeType.STRING },
      sortKey: ordenacao ? { name: ordenacao, type: AttributeType.STRING } : undefined,
      billingMode: BillingMode.PAY_PER_REQUEST,
      // Só há dados fictícios. Com dados reais, usar RETAIN.
      removalPolicy: RemovalPolicy.DESTROY,
    });
    new CfnOutput(this, `Tabela${nome}`, { value: tabela.tableName });
    return tabela;
  }
}
