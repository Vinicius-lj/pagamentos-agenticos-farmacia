import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../../App";
import { ErroCodigoMfa, ErroCredenciais } from "../../services/api";
import { criarMockStore } from "../../services/mockBackend";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("EntrarPage — erros de autenticação e modo api", () => {
  it("exibe erro de credenciais para e-mail inexistente no mock sem atalho de MFA", async () => {
    render(<App initialPath="/" />);

    fireEvent.change(screen.getByLabelText("E-mail"), {
      target: { value: "naoexiste@demo.com" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    const alerta = await screen.findByRole("alert");
    expect(alerta.textContent).toContain("E-mail ou senha incorretos");
    expect(screen.queryByRole("button", { name: "Usar 123456 e entrar" })).toBeNull();
  });

  it("exibe erro de credenciais para senha incorreta e limpa ao editar o campo", async () => {
    render(<App initialPath="/" />);

    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "senha-errada" } });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByText("E-mail ou senha incorretos")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "••••••••" } });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("exibe erro genérico quando o serviço de autenticação falha", async () => {
    const store = criarMockStore();
    store.auth.entrar = vi.fn().mockRejectedValueOnce(new Error("Servidor indisponível."));

    render(<App initialPath="/" customStore={store} />);
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    const alerta = await screen.findByRole("alert");
    expect(alerta.textContent).toContain("Não foi possível entrar");
    expect(alerta.textContent).toContain("Servidor indisponível.");
  });

  it("no modo api inicia vazio, oculta atalhos demo e trata credenciais, MFA, erro geral e sucesso", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.exemplo.invalid");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            mandato: null,
            estoque: null,
            pendencia: null,
            compras: [],
          }),
          { status: 200, headers: { "content-type": "application/json" } },
        ),
      ),
    );

    const autenticarApi = vi
      .fn()
      .mockRejectedValueOnce(new ErroCredenciais("E-mail ou senha incorretos."))
      .mockRejectedValueOnce(new ErroCodigoMfa("Código já usado ou vencido. Espere o próximo."))
      .mockRejectedValueOnce(new Error("Sem conexão com a internet."))
      .mockResolvedValueOnce({
        userId: "sub-1",
        email: "maria@continuo.demo",
        nome: "Maria",
        perfil: "paciente" as const,
        token: "token-teste",
      });

    render(<App initialPath="/" modoDados="api" autenticarApi={autenticarApi} />);

    const campoEmail = screen.getByLabelText("E-mail") as HTMLInputElement;
    const campoSenha = screen.getByLabelText("Senha") as HTMLInputElement;
    const campoCodigo = screen.getByLabelText("Código de 6 números") as HTMLInputElement;

    expect(campoEmail.value).toBe("");
    expect(campoSenha.value).toBe("");
    expect(campoCodigo.value).toBe("");
    expect(screen.queryByRole("button", { name: "Paciente" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Operadora" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Testar código 000000" })).toBeNull();

    fireEvent.change(campoEmail, { target: { value: "maria@continuo.demo" } });
    fireEvent.change(campoSenha, { target: { value: "SenhaForte!123" } });
    fireEvent.change(campoCodigo, { target: { value: "111111" } });

    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByText("E-mail ou senha incorretos")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(
      await screen.findByText("Código já usado ou vencido. Espere o próximo."),
    ).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Usar 123456 e entrar" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByText("Sem conexão com a internet.")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    expect(await screen.findByRole("heading", { name: "Comece pelo seu remédio" })).toBeTruthy();
    expect(screen.queryByText(/Helena/i)).toBeNull();
    expect(autenticarApi).toHaveBeenCalledTimes(4);
  });
});
