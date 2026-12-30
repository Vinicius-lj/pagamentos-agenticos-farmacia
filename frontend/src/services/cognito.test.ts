import { afterEach, expect, test, vi } from "vitest";
import { ErroCodigoMfa } from "./api";
import { entrarComCognito } from "./cognito";

const emBase64Url = (dados: object) =>
  btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(dados))))
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/, "");

const DESAFIO = { ChallengeName: "SOFTWARE_TOKEN_MFA", Session: "s1", ChallengeParameters: {} };

function responder(...respostas: { status?: number; corpo: object }[]) {
  const fetchFalso = vi.fn();
  for (const { status = 200, corpo } of respostas) {
    fetchFalso.mockResolvedValueOnce(new Response(JSON.stringify(corpo), { status }));
  }
  vi.stubGlobal("fetch", fetchFalso);
  return fetchFalso;
}

afterEach(() => vi.unstubAllGlobals());

test("entra com senha e código e lê o perfil do token", async () => {
  const dados = { sub: "abc", name: "Conceição", "cognito:groups": ["paciente"] };
  const chamadas = responder(
    { corpo: DESAFIO },
    { corpo: { AuthenticationResult: { IdToken: `x.${emBase64Url(dados)}.y`, AccessToken: "acesso" } } },
  );

  const sessao = await entrarComCognito("maria@continuo.demo", "senha", "123456");

  expect(sessao).toMatchObject({ userId: "abc", nome: "Conceição", perfil: "paciente", token: "acesso" });
  const segundo = JSON.parse(chamadas.mock.calls[1][1].body);
  expect(segundo.ChallengeResponses.SOFTWARE_TOKEN_MFA_CODE).toBe("123456");
});

test("código errado mostra o erro de código", async () => {
  responder({ corpo: DESAFIO }, { status: 400, corpo: { __type: "CodeMismatchException" } });

  await expect(entrarComCognito("a@b.c", "senha", "000000")).rejects.toBeInstanceOf(ErroCodigoMfa);
});

test("senha errada não revela se a conta existe", async () => {
  responder({ status: 400, corpo: { __type: "NotAuthorizedException" } });

  await expect(entrarComCognito("a@b.c", "errada", "123456")).rejects.toThrow("E-mail ou senha incorretos.");
});
