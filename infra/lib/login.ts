import { CfnOutput, Duration, RemovalPolicy } from "aws-cdk-lib";
import { HttpUserPoolAuthorizer } from "aws-cdk-lib/aws-apigatewayv2-authorizers";
import { Mfa, UserPool } from "aws-cdk-lib/aws-cognito";
import { Construct } from "constructs";

/** Frente 1: contas, segundo fator e a conferência do token na entrada da API. */
export class Login extends Construct {
  readonly autorizador: HttpUserPoolAuthorizer;

  constructor(scope: Construct, id: string) {
    super(scope, id);

    const usuarios = new UserPool(this, "Usuarios", {
      // As contas são criadas por um administrador, como em um convite da operadora.
      selfSignUpEnabled: false,
      signInAliases: { email: true },
      // Sem lembrar dispositivos: o segundo fator é pedido em todo login.
      mfa: Mfa.REQUIRED,
      mfaSecondFactor: { otp: true, sms: false },
      passwordPolicy: { minLength: 12 },
      removalPolicy: RemovalPolicy.DESTROY,
    });
    for (const grupo of ["paciente", "operadora"]) {
      usuarios.addGroup(`Grupo-${grupo}`, { groupName: grupo });
    }

    const site = usuarios.addClient("Site", {
      // O site roda no navegador e não consegue guardar um segredo.
      generateSecret: false,
      authFlows: { userPassword: true },
      preventUserExistenceErrors: true,
      accessTokenValidity: Duration.hours(1),
      idTokenValidity: Duration.hours(1),
      refreshTokenValidity: Duration.hours(8),
    });

    this.autorizador = new HttpUserPoolAuthorizer("Token", usuarios, { userPoolClients: [site] });
    new CfnOutput(this, "UsuariosId", { value: usuarios.userPoolId });
    new CfnOutput(this, "SiteClienteId", { value: site.userPoolClientId });
  }
}
