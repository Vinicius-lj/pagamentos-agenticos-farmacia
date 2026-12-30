import { afterEach, describe, expect, it, vi } from "vitest";
import { ErroCodigoMfa, ErroCredenciais } from "./api";
import { entrarComCognito } from "./cognito";

function emBase64Url(dados: object): string {
  const json = JSON.stringify(dados);
  const bytes = new TextEncoder().encode(json);
  let binario = "";
  for (const byte of bytes) {
    binario += String.fromCharCode(byte);
  }
  return btoa(binario).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function criarTokenTeste(payload: object): string {
  return [
    emBase64Url({ alg: "RS256", typ: "JWT" }),
    emBase64Url(payload),
    "assinatura-de-teste",
  ].join(".");
}

function respostaJson(corpo: object, status = 200): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const DESAFIO_MFA = {
  ChallengeName: "SOFTWARE_TOKEN_MFA",
  Session: "sessao-mfa-1",
  ChallengeParameters: { USER_ID_FOR_SRP: "usuario-srp-1" },
};

const OPCOES_TESTE = {
  clientId: "cliente-teste",
  apiUrl: "https://api.exemplo.invalid",
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("entrarComCognito", () => {
  it("autentica paciente, envia Bearer em GET /eu e retorna perfil da API", async () => {
    const idToken = criarTokenTeste({
      sub: "sub-paciente-1",
      name: "Maria Silva",
      "cognito:groups": ["paciente"],
    });
    const accessToken = "acesso-simulado-paciente";

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(respostaJson(DESAFIO_MFA))
      .mockResolvedValueOnce(
        respostaJson({
          AuthenticationResult: {
            IdToken: idToken,
            AccessToken: accessToken,
          },
        }),
      )
      .mockResolvedValueOnce(
        respostaJson({
          userId: "sub-paciente-1",
          grupos: ["paciente"],
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const sessao = await entrarComCognito(
      "  paciente@continuo.demo  ",
      "SenhaForte!123",
      "654321",
      OPCOES_TESTE,
    );

    expect(sessao).toEqual({
      userId: "sub-paciente-1",
      email: "paciente@continuo.demo",
      nome: "Maria Silva",
      perfil: "paciente",
      token: accessToken,
    });

    const [urlInicio, initInicio] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(urlInicio).toBe("https://cognito-idp.us-east-1.amazonaws.com/");
    expect((initInicio.headers as Record<string, string>)["x-amz-target"]).toBe(
      "AWSCognitoIdentityProviderService.InitiateAuth",
    );
    expect(JSON.parse(String(initInicio.body))).toEqual({
      ClientId: "cliente-teste",
      AuthFlow: "USER_PASSWORD_AUTH",
      AuthParameters: {
        USERNAME: "paciente@continuo.demo",
        PASSWORD: "SenhaForte!123",
      },
    });

    const [, initMfa] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect((initMfa.headers as Record<string, string>)["x-amz-target"]).toBe(
      "AWSCognitoIdentityProviderService.RespondToAuthChallenge",
    );
    expect(JSON.parse(String(initMfa.body))).toEqual({
      ClientId: "cliente-teste",
      ChallengeName: "SOFTWARE_TOKEN_MFA",
      Session: "sessao-mfa-1",
      ChallengeResponses: {
        USERNAME: "usuario-srp-1",
        SOFTWARE_TOKEN_MFA_CODE: "654321",
      },
    });

    const [urlEu, initEu] = fetchMock.mock.calls[2] as [string, RequestInit];
    expect(urlEu).toBe("https://api.exemplo.invalid/eu");
    expect((initEu.headers as Record<string, string>).authorization).toBe(
      `Bearer ${accessToken}`,
    );
  });

  it("resolve perfil operadora a partir dos grupos retornados por GET /eu", async () => {
    const idToken = criarTokenTeste({
      sub: "sub-op-1",
      name: "Plano Saúde Demo",
    });

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(respostaJson(DESAFIO_MFA))
      .mockResolvedValueOnce(
        respostaJson({
          AuthenticationResult: {
            IdToken: idToken,
            AccessToken: "acesso-simulado-op",
          },
        }),
      )
      .mockResolvedValueOnce(
        respostaJson({
          userId: "sub-op-1",
          grupos: ["operadora"],
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    const sessao = await entrarComCognito(
      "operadora@continuo.demo",
      "SenhaForte!123",
      "112233",
      OPCOES_TESTE,
    );

    expect(sessao.perfil).toBe("operadora");
    expect(sessao.nome).toBe("Plano Saúde Demo");
  });

  it("lança ErroCredenciais para NotAuthorizedException na etapa de senha", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(
          respostaJson({ __type: "com.amazonaws.cognito#NotAuthorizedException" }, 400),
        ),
    );

    await expect(
      entrarComCognito("naoexiste@continuo.demo", "errada", "123456", OPCOES_TESTE),
    ).rejects.toBeInstanceOf(ErroCredenciais);
  });

  it("lança ErroCodigoMfa para CodeMismatchException, ExpiredCodeException e sessão MFA expirada", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(respostaJson(DESAFIO_MFA))
        .mockResolvedValueOnce(
          respostaJson({ __type: "CodeMismatchException" }, 400),
        ),
    );
    await expect(
      entrarComCognito("paciente@continuo.demo", "SenhaForte!123", "000000", OPCOES_TESTE),
    ).rejects.toBeInstanceOf(ErroCodigoMfa);

    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(respostaJson(DESAFIO_MFA))
        .mockResolvedValueOnce(
          respostaJson({ __type: "ExpiredCodeException" }, 400),
        ),
    );
    await expect(
      entrarComCognito("paciente@continuo.demo", "SenhaForte!123", "111111", OPCOES_TESTE),
    ).rejects.toThrow("Código já usado ou vencido. Espere o próximo.");

    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(respostaJson(DESAFIO_MFA))
        .mockResolvedValueOnce(
          respostaJson({ __type: "NotAuthorizedException" }, 400),
        ),
    );
    await expect(
      entrarComCognito("paciente@continuo.demo", "SenhaForte!123", "111111", OPCOES_TESTE),
    ).rejects.toBeInstanceOf(ErroCodigoMfa);
  });

  it("informa quando a conta ainda não configurou o autenticador (MFA_SETUP)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(respostaJson({ ChallengeName: "MFA_SETUP" })),
    );

    await expect(
      entrarComCognito("novo@continuo.demo", "SenhaForte!123", "123456", OPCOES_TESTE),
    ).rejects.toThrow("Esta conta ainda não configurou o aplicativo autenticador.");
  });

  it("recusa login quando GET /eu não retorna grupo liberado", async () => {
    const idToken = criarTokenTeste({ sub: "sub-sem-grupo" });
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(respostaJson(DESAFIO_MFA))
        .mockResolvedValueOnce(
          respostaJson({
            AuthenticationResult: {
              IdToken: idToken,
              AccessToken: "acesso-sem-grupo",
            },
          }),
        )
        .mockResolvedValueOnce(respostaJson({ userId: "sub-sem-grupo", grupos: [] })),
    );

    await expect(
      entrarComCognito("semgrupo@continuo.demo", "SenhaForte!123", "123456", OPCOES_TESTE),
    ).rejects.toThrow("Sua conta não possui perfil de acesso liberado.");
  });

  it("trata falha de rede e ausência de clientId", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValueOnce(new TypeError("Failed to fetch")));
    await expect(
      entrarComCognito("paciente@continuo.demo", "SenhaForte!123", "123456", OPCOES_TESTE),
    ).rejects.toThrow("Não foi possível conectar ao servidor de autenticação. Tente novamente.");

    await expect(
      entrarComCognito("paciente@continuo.demo", "SenhaForte!123", "123456", {
        clientId: "",
        apiUrl: "https://api.exemplo.invalid",
      }),
    ).rejects.toThrow("VITE_COGNITO_CLIENT_ID");
  });
});
