# Login e API (frente 1)

Infraestrutura em `infra/lib/login.ts`. Leitura do usuário em `backend/src/continuo/identidade.py`.

## Como funciona

1. O site envia e-mail e senha ao Cognito, que pede o código do aplicativo autenticador.
2. Com o código certo, o Cognito devolve os tokens.
3. O site envia o **token de acesso** em cada chamada: `authorization: Bearer <token>`.
4. O API Gateway confere o token antes de chamar qualquer Lambda. Só `/saude` é pública.
5. A Lambda lê o usuário e o grupo do token, nunca do corpo do pedido.

## Contas de teste

```bash
pip install boto3 qrcode
python scripts/criar_usuario_demo.py --email paciente@continuo.demo --nome Maria --grupo paciente
python scripts/testar_login.py --email paciente@continuo.demo
```

O segundo comando chama `GET /eu` sem e com login. O esperado é `401` e depois `200`, com o grupo.

## Para a frente 4: ligar a tela ao login real

Nada foi alterado em `frontend/`. Para ligar:

1. Criar `frontend/.env.local`, que não vai para o Git, com os valores de `infra/cdk.out/saidas.json`:

   ```
   VITE_DATA_MODE=api
   VITE_API_URL=<ApiUrl>
   VITE_COGNITO_CLIENT_ID=<LoginSiteClienteId...>
   ```

2. Criar `frontend/src/services/cognito.ts` com o código abaixo. Ele tem a mesma assinatura de `AuthService.entrar`.
3. Em `AppContext.tsx`, chamar `entrarComCognito` no lugar de `store.auth.entrar` quando `MODO_DADOS === "api"`.
4. Em `EntrarPage.tsx`, mostrar a mensagem dos erros que não são `ErroCodigoMfa`. Hoje, uma senha errada volta para a tela sem aviso. O botão Paciente também preenche `paciente@demo.com`, que não existe no Cognito.
5. Ao assinar um mandato ou aprovar uma exceção, pedir **senha e código**, e entrar de novo. O backend só aceita um login feito nos últimos 5 minutos e depois do pedido.

Cada código do aplicativo vale uma vez. Confirmar logo após o login exige esperar o próximo.

O CORS libera `http://localhost:5173`. O endereço do Amplify entra quando o site for publicado.

```ts
import type { SessaoUsuario } from "../domain/types";
import { ErroCodigoMfa } from "./api";

const ENDERECO = "https://cognito-idp.us-east-1.amazonaws.com/";
const CLIENTE_ID: string = import.meta.env.VITE_COGNITO_CLIENT_ID ?? "";

async function chamar(operacao: string, corpo: object) {
  const resposta = await fetch(ENDERECO, {
    method: "POST",
    headers: {
      "content-type": "application/x-amz-json-1.1",
      "x-amz-target": `AWSCognitoIdentityProviderService.${operacao}`,
    },
    body: JSON.stringify({ ClientId: CLIENTE_ID, ...corpo }),
  });
  const dados = await resposta.json();
  if (resposta.ok) return dados;

  const tipo = String(dados.__type).split("#").pop();
  if (tipo === "CodeMismatchException") throw new ErroCodigoMfa();
  // Cada código vale uma vez. Confirmar logo após o login exige esperar o seguinte.
  if (tipo === "ExpiredCodeException") {
    throw new ErroCodigoMfa("Código já usado ou vencido. Espere o próximo.");
  }
  if (tipo === "NotAuthorizedException") throw new Error("E-mail ou senha incorretos.");
  throw new Error(`Não foi possível entrar (${tipo}).`);
}

/** Só para exibição. Quem confere a assinatura do token é a API. */
function lerToken(token: string) {
  const base64 = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
  const bytes = Uint8Array.from(atob(base64), (letra) => letra.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes));
}

/** Login com senha e código. Também serve para confirmar uma assinatura. */
export async function entrarComCognito(
  email: string,
  senha: string,
  codigoMfa: string,
): Promise<SessaoUsuario> {
  const inicio = await chamar("InitiateAuth", {
    AuthFlow: "USER_PASSWORD_AUTH",
    AuthParameters: { USERNAME: email.trim(), PASSWORD: senha },
  });
  if (inicio.ChallengeName !== "SOFTWARE_TOKEN_MFA") {
    throw new Error("Esta conta ainda não configurou o aplicativo autenticador.");
  }
  const { AuthenticationResult: tokens } = await chamar("RespondToAuthChallenge", {
    ChallengeName: "SOFTWARE_TOKEN_MFA",
    Session: inicio.Session,
    ChallengeResponses: {
      USERNAME: inicio.ChallengeParameters?.USER_ID_FOR_SRP ?? email.trim(),
      SOFTWARE_TOKEN_MFA_CODE: codigoMfa.trim(),
    },
  });

  const { sub, name, "cognito:groups": grupos = [] } = lerToken(tokens.IdToken);
  return {
    userId: sub,
    email: email.trim(),
    nome: name ?? email.trim(),
    perfil: grupos.includes("operadora") ? "operadora" : "paciente",
    token: tokens.AccessToken,
  };
}
```

## Decisões

- **Sem autocadastro.** A conta representa o convite feito pela operadora.
- **Aplicativo autenticador, e não SMS.** Não tem custo por envio nem depende da operadora de telefonia.
- **Segundo fator em todo login.** Não há opção de lembrar o dispositivo.
- **Senha enviada por HTTPS, sem SRP.** Evita uma biblioteca no site. Em produção, usar SRP ou passkey.
