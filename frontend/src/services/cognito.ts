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
  throw new Error("Não foi possível entrar. Tente novamente.");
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
