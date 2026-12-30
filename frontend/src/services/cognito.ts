import type { PerfilUsuario, SessaoUsuario } from "../domain/types";
import { API_URL, COGNITO_CLIENT_ID, ErroCodigoMfa, ErroCredenciais, obterIdentidade } from "./api";

const ENDPOINT_PADRAO = "https://cognito-idp.us-east-1.amazonaws.com/";

export interface OpcoesCognito {
  clientId?: string;
  apiUrl?: string;
  endpoint?: string;
}

type EtapaLogin = "credenciais" | "mfa";

interface PayloadIdToken {
  sub?: unknown;
  name?: unknown;
  "cognito:groups"?: unknown;
}

function decodificarPayloadToken(token: string): PayloadIdToken {
  const partePayload = token.split(".")[1];
  if (!partePayload) {
    throw new Error("Não foi possível ler os dados da sessão.");
  }
  const base64SemPad = partePayload.replace(/-/g, "+").replace(/_/g, "/");
  const base64 = base64SemPad.padEnd(Math.ceil(base64SemPad.length / 4) * 4, "=");
  const bytes = Uint8Array.from(atob(base64), (letra) => letra.charCodeAt(0));
  return JSON.parse(new TextDecoder().decode(bytes)) as PayloadIdToken;
}

async function chamarCognito(
  endpoint: string,
  clientId: string,
  operacao: string,
  corpo: Record<string, unknown>,
  etapa: EtapaLogin,
): Promise<Record<string, unknown>> {
  let resposta: Response;
  try {
    resposta = await fetch(endpoint, {
      method: "POST",
      headers: {
        "content-type": "application/x-amz-json-1.1",
        "x-amz-target": `AWSCognitoIdentityProviderService.${operacao}`,
      },
      body: JSON.stringify({ ClientId: clientId, ...corpo }),
    });
  } catch {
    throw new Error("Não foi possível conectar ao servidor de autenticação. Tente novamente.");
  }

  let dados: Record<string, unknown> = {};
  try {
    dados = (await resposta.json()) as Record<string, unknown>;
  } catch {
    dados = {};
  }

  if (resposta.ok) {
    return dados;
  }

  const tipo = String(dados.__type ?? "").split("#").pop() ?? "";
  if (
    etapa === "credenciais" &&
    (tipo === "NotAuthorizedException" ||
      tipo === "UserNotFoundException" ||
      tipo === "InvalidParameterException")
  ) {
    throw new ErroCredenciais("E-mail ou senha incorretos.");
  }
  if (etapa === "mfa" && tipo === "NotAuthorizedException") {
    throw new ErroCodigoMfa(
      "Código já usado ou verificação expirada. Espere o próximo código e tente novamente.",
    );
  }
  if (tipo === "CodeMismatchException" || tipo === "EnableSoftwareTokenMFAException") {
    throw new ErroCodigoMfa("Código incorreto. Confira o aplicativo autenticador e tente novamente.");
  }
  if (tipo === "ExpiredCodeException") {
    throw new ErroCodigoMfa("Código já usado ou vencido. Espere o próximo.");
  }
  if (etapa === "mfa" && tipo === "InvalidParameterException") {
    throw new ErroCodigoMfa("Informe um código válido de 6 números.");
  }
  if (tipo === "TooManyRequestsException" || tipo === "LimitExceededException") {
    throw new Error("Muitas tentativas em sequência. Aguarde um instante e tente novamente.");
  }
  throw new Error(tipo ? `Não foi possível entrar (${tipo}).` : "Não foi possível entrar. Tente novamente.");
}

function resolverPerfil(grupos: string[]): PerfilUsuario {
  if (grupos.includes("operadora")) return "operadora";
  if (grupos.includes("paciente")) return "paciente";
  throw new Error("Sua conta não possui perfil de acesso liberado.");
}

/**
 * Login com e-mail, senha e código TOTP no Amazon Cognito (sem bibliotecas externas).
 * Quando `apiUrl` está configurada, confirma o token e os grupos em `GET /eu`.
 */
export async function entrarComCognito(
  email: string,
  senha: string,
  codigoMfa: string,
  opcoes: OpcoesCognito = {},
): Promise<SessaoUsuario> {
  const clientId = opcoes.clientId ?? COGNITO_CLIENT_ID;
  const apiUrl = opcoes.apiUrl ?? API_URL;
  const endpoint = opcoes.endpoint ?? ENDPOINT_PADRAO;

  if (!clientId) {
    throw new Error("Configuração de login ausente (VITE_COGNITO_CLIENT_ID).");
  }

  const emailLimpo = email.trim();
  const inicio = await chamarCognito(
    endpoint,
    clientId,
    "InitiateAuth",
    {
      AuthFlow: "USER_PASSWORD_AUTH",
      AuthParameters: { USERNAME: emailLimpo, PASSWORD: senha },
    },
    "credenciais",
  );

  if (inicio.ChallengeName !== "SOFTWARE_TOKEN_MFA") {
    throw new Error("Esta conta ainda não configurou o aplicativo autenticador.");
  }

  const challengeParams = (inicio.ChallengeParameters ?? {}) as Record<string, unknown>;
  const usernameDesafio =
    typeof challengeParams.USER_ID_FOR_SRP === "string"
      ? challengeParams.USER_ID_FOR_SRP
      : emailLimpo;

  const respostaMfa = await chamarCognito(
    endpoint,
    clientId,
    "RespondToAuthChallenge",
    {
      ChallengeName: "SOFTWARE_TOKEN_MFA",
      Session: inicio.Session,
      ChallengeResponses: {
        USERNAME: usernameDesafio,
        SOFTWARE_TOKEN_MFA_CODE: codigoMfa.trim(),
      },
    },
    "mfa",
  );

  const tokens = respostaMfa.AuthenticationResult as
    | { AccessToken?: unknown; IdToken?: unknown }
    | undefined;
  if (typeof tokens?.AccessToken !== "string" || typeof tokens?.IdToken !== "string") {
    throw new Error("Não foi possível concluir o login. Tente novamente.");
  }

  const idPayload = decodificarPayloadToken(tokens.IdToken);
  const gruposToken = Array.isArray(idPayload["cognito:groups"])
    ? idPayload["cognito:groups"].filter((g): g is string => typeof g === "string")
    : [];

  let userId = typeof idPayload.sub === "string" ? idPayload.sub : "";
  let grupos = gruposToken;

  if (apiUrl) {
    const identidade = await obterIdentidade(tokens.AccessToken, apiUrl);
    userId = identidade.userId;
    grupos = identidade.grupos;
  }

  const perfil = resolverPerfil(grupos);
  const nome =
    typeof idPayload.name === "string" && idPayload.name.trim()
      ? idPayload.name.trim()
      : emailLimpo;

  return {
    userId,
    email: emailLimpo,
    nome,
    perfil,
    token: tokens.AccessToken,
  };
}
