import { CfnOutput } from "aws-cdk-lib";
import { CfnApp, CfnBranch } from "aws-cdk-lib/aws-amplify";
import { Construct } from "constructs";

const RAMO = "main";

// Limita de onde a página pode carregar código e para onde pode enviar dados.
const politica = [
  "default-src 'self'",
  "connect-src 'self' https://cognito-idp.us-east-1.amazonaws.com https://*.execute-api.us-east-1.amazonaws.com",
  "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com",
  "font-src https://fonts.gstatic.com",
  "img-src 'self' data:",
  "frame-ancestors 'none'",
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

const cabecalhos = {
  "Content-Security-Policy": politica,
  "Strict-Transport-Security": "max-age=31536000",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
};

/** Frente 1: hospedagem do site. O conteúdo é enviado por `scripts/publicar_site.py`. */
export class Site extends Construct {
  readonly url: string;

  constructor(scope: Construct, id: string) {
    super(scope, id);

    const app = new CfnApp(this, "App", {
      name: "continuo",
      // Endereços como /paciente existem só no React. Arquivos com extensão ficam de fora.
      customRules: [{ source: "</^[^.]+$/>", target: "/index.html", status: "200" }],
      customHeaders: [
        "customHeaders:",
        "  - pattern: '**'",
        "    headers:",
        ...Object.entries(cabecalhos).flatMap(([nome, valor]) => [
          `      - key: '${nome}'`,
          `        value: "${valor}"`,
        ]),
      ].join("\n"),
    });
    // Sem repositório ligado: um merge não muda o site durante a avaliação.
    new CfnBranch(this, "Ramo", { appId: app.attrAppId, branchName: RAMO, enableAutoBuild: false });

    this.url = `https://${RAMO}.${app.attrDefaultDomain}`;
    new CfnOutput(this, "AppId", { value: app.attrAppId });
    new CfnOutput(this, "Url", { value: this.url });
  }
}
