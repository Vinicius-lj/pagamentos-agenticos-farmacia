import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import indicadoresSimuladosJson from "./indicadoresSimulados.json";
import { ErroApi } from "./api";
import { criarApiStore, mapearPainelParaResumo } from "./apiBackend";

function respostaJson(corpo: object, status = 200): Response {
  return new Response(JSON.stringify(corpo), {
    status,
    headers: { "content-type": "application/json" },
  });
}

const CATALOGO_EXEMPLO = {
  produtos: [
    {
      sku: "losartana-50mg-30cp-lab-a",
      titulo: "Losartana potássica 50 mg · 30 comprimidos",
      laboratorio: "Laboratório A",
      principioAtivo: "losartana potassica",
      dosagemMg: 50,
      forma: "comprimido",
      quantidade: 30,
      generico: true,
      retencaoReceita: false,
    },
    {
      sku: "controlado-10mg",
      titulo: "Controlado 10 mg",
      laboratorio: "Laboratório C",
      principioAtivo: "exemplo controlado",
      dosagemMg: 10,
      forma: "comprimido",
      quantidade: 30,
      generico: false,
      retencaoReceita: true,
    },
  ],
  farmacias: [
    { farmaciaId: "farmacia-alfa", nome: "Farmácia Alfa" },
    { farmaciaId: "farmacia-beta", nome: "Farmácia Beta" },
  ],
};

const MANDATO_ATIVO = {
  mandateId: "m-maria-1",
  situacao: "ATIVO" as const,
  criadoEm: "2026-12-31T10:00:00Z",
  assinadoEm: "2026-12-31T10:01:00Z",
  revogadoEm: null,
  proximaConsultaEm: "2027-01-04T10:01:00Z",
  sku: "losartana-50mg-30cp-lab-a",
  titulo: "Losartana potássica 50 mg · 30 comprimidos",
  principioAtivo: "losartana potassica",
  dosagemMg: 50,
  forma: "comprimido",
  quantidade: 30,
  aceitaGenerico: true,
  produtosAceitos: [
    {
      sku: "losartana-50mg-30cp-lab-a",
      titulo: "Losartana potássica 50 mg · 30 comprimidos",
      laboratorio: "Laboratório A",
    },
  ],
  farmacias: CATALOGO_EXEMPLO.farmacias,
  consumoDiario: 1,
  comprimidosEmCasa: 16,
  maxPorCompraCentavos: 4500,
  maxTotalCentavos: 54000,
  maxCompras: 12,
  intervaloMinimoDias: 25,
  validoAte: "2027-10-27T02:59:59Z",
  preferencia: "Prefiro entrega à tarde",
  cicloAtual: "001",
  totalGastoCentavos: 3800,
  quantidadeCompras: 1,
};

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("apiBackend e fluxo real em modo api", () => {
  it("mapeia GET /painel usando sessao.nome e nunca Helena", () => {
    const resumo = mapearPainelParaResumo(
      {
        mandato: MANDATO_ATIVO,
        estoque: { comprimidos: 16, dias: 16, consumoDiario: 1 },
        pendencia: null,
        compras: [
          {
            mandateId: "m-maria-1",
            ciclo: "001",
            situacao: "CONFIRMADA",
            farmacia: "Farmácia Alfa",
            titulo: "Losartana potássica 50 mg · 30 comprimidos",
            comprimidos: 30,
            precoCentavos: 3200,
            freteCentavos: 600,
            valorCentavos: 3800,
            codigo: "PED-001",
            justificativa: "Menor valor total.",
            transacao: "0xabc123",
            reservadaEm: "2026-12-31T12:00:00Z",
            entregaPrevista: "2027-01-05T12:00:00Z",
            entregueEm: null,
          },
        ],
      },
      "Maria Silva",
    );

    expect(resumo.nome).toBe("Maria Silva");
    expect(resumo.mandato?.produtoTitulo).toBe("Losartana potássica 50 mg · 30 comprimidos");
    expect(resumo.mandato?.estoqueInicial).toBe(16);
    expect(resumo.mandato?.totalGastoCentavos).toBe(3800);
    expect(resumo.estoque?.comprimidos).toBe(16);
    expect(resumo.ultimaCompra?.codigoPedido).toBe("PED-001");
    expect(resumo.ultimaCompra?.exploradorUrl).toBe("https://sepolia.basescan.org/tx/0xabc123");
  });

  it("fluxo completo da Maria no modo api: criar, reautenticar, assinar e revogar", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.exemplo.invalid");

    const chamadas: Array<{ metodo: string; url: string; auth?: string; body?: unknown }> = [];
    let estadoMandato: "NENHUM" | "ATIVO" | "REVOGADO" = "NENHUM";

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const metodo = init?.method ?? "GET";
      const headers = (init?.headers ?? {}) as Record<string, string>;
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      chamadas.push({ metodo, url, auth: headers.authorization, body });

      if (metodo === "GET" && url.endsWith("/painel")) {
        if (estadoMandato === "NENHUM") {
          return respostaJson({ mandato: null, estoque: null, pendencia: null, compras: [] });
        }
        return respostaJson({
          mandato: { ...MANDATO_ATIVO, situacao: estadoMandato },
          estoque: { comprimidos: 16, dias: 16, consumoDiario: 1 },
          pendencia: null,
          compras: [],
        });
      }
      if (metodo === "GET" && url.endsWith("/catalogo")) {
        return respostaJson(CATALOGO_EXEMPLO);
      }
      if (metodo === "POST" && url.endsWith("/mandatos")) {
        return respostaJson(
          {
            mandateId: "m-maria-1",
            resumo: "sha256-resumo-exato",
            pedido: {
              ...MANDATO_ATIVO,
              ...body,
              titulo: "Losartana potássica 50 mg · 30 comprimidos",
              farmacias: CATALOGO_EXEMPLO.farmacias,
              validoAte: "2027-10-27T02:59:59Z",
              intervaloMinimoDias: 25,
            },
          },
          201,
        );
      }
      if (metodo === "POST" && url.endsWith("/mandatos/m-maria-1/assinatura")) {
        expect(headers.authorization).toBe("Bearer token-step-up");
        expect(body).toEqual({ resumo: "sha256-resumo-exato" });
        estadoMandato = "ATIVO";
        return respostaJson({ ...MANDATO_ATIVO, situacao: "ATIVO" }, 200);
      }
      if (metodo === "POST" && url.endsWith("/mandatos/m-maria-1/revogacao")) {
        estadoMandato = "REVOGADO";
        return respostaJson({ ...MANDATO_ATIVO, situacao: "REVOGADO" }, 200);
      }
      return respostaJson({ codigo: "NAO_ENCONTRADO", mensagem: "Rota inesperada" }, 404);
    });
    vi.stubGlobal("fetch", fetchMock);

    const autenticarApi = vi
      .fn()
      .mockResolvedValueOnce({
        userId: "sub-maria",
        email: "maria@continuo.demo",
        nome: "Maria",
        perfil: "paciente" as const,
        token: "token-inicial",
      })
      .mockResolvedValueOnce({
        userId: "sub-maria",
        email: "maria@continuo.demo",
        nome: "Maria",
        perfil: "paciente" as const,
        token: "token-step-up",
      });

    render(<App initialPath="/" modoDados="api" autenticarApi={autenticarApi} />);

    // 1. Login inicial da Maria
    fireEvent.change(screen.getByLabelText("E-mail"), {
      target: { value: "maria@continuo.demo" },
    });
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "Senha!123" } });
    fireEvent.change(screen.getByLabelText("Código de 6 números"), {
      target: { value: "111222" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByRole("heading", { name: "Comece pelo seu remédio" })).toBeTruthy();
    expect(
      screen.getByText("Olá, Maria. Você ainda não tem uma autorização de reposição."),
    ).toBeTruthy();
    expect(screen.queryByText(/Helena/i)).toBeNull();
    expect(screen.queryByText(/Explore outros cenários/i)).toBeNull();

    // 2. Criar rascunho de autorização carregando GET /catalogo
    fireEvent.click(screen.getByRole("link", { name: "Criar autorização" }));
    expect(await screen.findByRole("heading", { name: "Nova autorização" })).toBeTruthy();
    await waitFor(() => {
      expect(screen.getByText("Farmácia Alfa")).toBeTruthy();
    });

    fireEvent.change(screen.getByLabelText("Preferência de entrega"), {
      target: { value: "Prefiro entrega à tarde" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Revisar autorização" }));

    // 3. Etapa 2 exige senha e código novo (step-up MFA)
    expect(await screen.findByRole("heading", { name: "Revisão e assinatura" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Testar código 000000" })).toBeNull();

    fireEvent.change(screen.getByLabelText("Sua senha"), { target: { value: "Senha!123" } });
    fireEvent.change(screen.getByLabelText("Código de 6 números"), {
      target: { value: "333444" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Assinar autorização" }));

    // 4. Painel atualizado com o nome da Maria (sessao.nome) e confirmação da autorização recém-assinada
    expect(await screen.findByRole("heading", { name: "Olá, Maria" })).toBeTruthy();
    expect(screen.getByText("Tudo pronto para começar")).toBeTruthy();
    expect(autenticarApi).toHaveBeenCalledTimes(2);
    expect(autenticarApi).toHaveBeenNthCalledWith(2, "maria@continuo.demo", "Senha!123", "333444");

    // 5. Desligar autorização via POST /mandatos/{id}/revogacao
    fireEvent.click(screen.getByRole("link", { name: "Autorização" }));
    expect(await screen.findByRole("heading", { name: "Sua autorização" })).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Desligar reposição automática" }));
    fireEvent.click(screen.getByRole("button", { name: "Sim, desligar" }));

    expect(await screen.findByText("Reposição desligada")).toBeTruthy();
    expect(chamadas.some((c) => c.url.endsWith("/mandatos/m-maria-1/revogacao"))).toBe(true);
  });

  it("propaga ErroApi com mensagem legível do backend e busca indicadores da operadora", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        respostaJson(
          { codigo: "CONFIRMAR_DE_NOVO", mensagem: "Confirme com sua senha e o código do aplicativo." },
          403,
        ),
      )
      .mockResolvedValueOnce(respostaJson({ populacaoSimulada: 100 }, 200));
    vi.stubGlobal("fetch", fetchMock);

    const store = criarApiStore({
      baseUrl: "https://api.exemplo.invalid",
      obterSessao: () => ({
        userId: "sub-1",
        email: "op@continuo.demo",
        nome: "Operadora",
        perfil: "operadora",
        token: "token-op",
      }),
    });

    await expect(store.paciente.assinarAutorizacao!("m-1", "resumo")).rejects.toMatchObject({
      name: "ErroApi",
      status: 403,
      codigo: "CONFIRMAR_DE_NOVO",
      message: "Confirme com sua senha e o código do aplicativo.",
    } satisfies Partial<ErroApi>);

    const indicadores = await store.operadora.obterIndicadores();
    expect(indicadores.populacaoSimulada).toBe(100);
    const [urlInd, initInd] = fetchMock.mock.calls[1] as [string, RequestInit];
    expect(urlInd).toBe("https://api.exemplo.invalid/operadora/indicadores");
    expect((initInd.headers as Record<string, string>).authorization).toBe("Bearer token-op");
  });

  it("PainelOperadoraPage exibe erro e recupera ao clicar em Tentar novamente", async () => {
    vi.stubEnv("VITE_API_URL", "https://api.exemplo.invalid");
    let tentativas = 0;

    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/operadora/indicadores")) {
          tentativas += 1;
          if (tentativas === 1) {
            return respostaJson({ erro: "Serviço temporariamente indisponível." }, 503);
          }
          return respostaJson(indicadoresSimuladosJson, 200);
        }
        return respostaJson({ erro: "Rota inesperada" }, 404);
      }),
    );

    const autenticarApi = vi.fn().mockResolvedValueOnce({
      userId: "sub-op",
      email: "operadora@continuo.demo",
      nome: "Operadora",
      perfil: "operadora" as const,
      token: "token-op",
    });

    render(<App initialPath="/" modoDados="api" autenticarApi={autenticarApi} />);
    fireEvent.change(screen.getByLabelText("E-mail"), {
      target: { value: "operadora@continuo.demo" },
    });
    fireEvent.change(screen.getByLabelText("Senha"), { target: { value: "Senha!123" } });
    fireEvent.change(screen.getByLabelText("Código de 6 números"), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByText("Serviço temporariamente indisponível.")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Tentar novamente" }));

    expect(await screen.findByRole("heading", { name: "Painel da operadora" })).toBeTruthy();
    expect(tentativas).toBe(2);
  });
});
