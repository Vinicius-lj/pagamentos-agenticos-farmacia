import { CfnOutput, Duration, RemovalPolicy } from "aws-cdk-lib";
import { Key, KeySpec, KeyUsage } from "aws-cdk-lib/aws-kms";
import { Construct } from "constructs";

/**
 * Frente 1: chaves de assinatura. A parte privada nunca sai do KMS.
 *
 * São separadas para que quem paga não consiga forjar a autorização do paciente.
 */
export class Chaves extends Construct {
  readonly chaves = {
    plataforma: this.criarChave("Plataforma", "Assina a autorizacao do paciente", KeySpec.ECC_NIST_P256),
    agente: this.criarChave("Agente", "Fecha os mandatos de cada compra", KeySpec.ECC_NIST_P256),
    farmacia: this.criarChave("Farmacia", "Assina checkout e recibos em nome das farmacias", KeySpec.ECC_NIST_P256),
    // Curva usada pela Base Sepolia.
    carteira: this.criarChave("Carteira", "Paga com USDC de teste", KeySpec.ECC_SECG_P256K1),
  };

  private criarChave(nome: string, descricao: string, keySpec: KeySpec) {
    const chave = new Key(this, nome, {
      description: `Continuo: ${descricao}`,
      keySpec,
      keyUsage: KeyUsage.SIGN_VERIFY,
      // Só há ativos de teste. O KMS ainda espera 7 dias antes de apagar.
      removalPolicy: RemovalPolicy.DESTROY,
      pendingWindow: Duration.days(7),
    });
    new CfnOutput(this, `Chave${nome}`, { value: chave.keyId });
    return chave;
  }
}
