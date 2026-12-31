import type {
  CenarioDemo,
  CompraDetalhe,
  DadosNovaAutorizacao,
  ExcecaoPendente,
  FarmaciaCatalogo,
  IndicadoresOperadora,
  ProdutoCatalogo,
  RascunhoAutorizacao,
  ResumoPaciente,
  SessaoUsuario,
} from "../domain/types";

export interface AuthService {
  entrar(email: string, senha: string, codigoMfa: string): Promise<SessaoUsuario>;
  sair(): Promise<void>;
}

export interface OpcoesAprovacao {
  valorCentavos?: number;
  tokenConfirmacao?: string;
}

export interface PacienteService {
  obterResumo(): Promise<ResumoPaciente>;
  listarCompras(): Promise<CompraDetalhe[]>;
  obterCompra(id: string): Promise<CompraDetalhe | null>;
  listarProdutos(): Promise<ProdutoCatalogo[]>;
  listarFarmacias(): Promise<FarmaciaCatalogo[]>;
  enviarRecado(mensagem: string): Promise<ResumoPaciente>;
  revisarPendencia?(excecaoId: string): Promise<ExcecaoPendente>;
  aprovarPendencia(
    excecaoId: string,
    codigoMfa: string,
    opcoes?: OpcoesAprovacao,
  ): Promise<CompraDetalhe | null>;
  recusarPendencia(excecaoId: string): Promise<ResumoPaciente>;
  limparAvisoSemCompra(): Promise<ResumoPaciente>;
  rascunharAutorizacao?(dados: DadosNovaAutorizacao): Promise<RascunhoAutorizacao>;
  assinarAutorizacao?(
    mandateId: string,
    resumo: string,
    tokenConfirmacao?: string,
  ): Promise<ResumoPaciente>;
  criarAutorizacao(dados: DadosNovaAutorizacao, codigoMfa: string): Promise<ResumoPaciente>;
  desligarAutorizacao(): Promise<ResumoPaciente>;
  aplicarCenarioDemo(cenario: CenarioDemo): Promise<ResumoPaciente>;
}

export interface OperadoraService {
  obterIndicadores(): Promise<IndicadoresOperadora>;
}

export class ErroCredenciais extends Error {
  constructor(mensagem = "E-mail ou senha incorretos.") {
    super(mensagem);
    this.name = "ErroCredenciais";
  }
}

export class ErroCodigoMfa extends Error {
  constructor(mensagem = "Código incorreto") {
    super(mensagem);
    this.name = "ErroCodigoMfa";
  }
}

export class ErroApi extends Error {
  readonly status: number;
  readonly codigo?: string;

  constructor(mensagem: string, status: number, codigo?: string) {
    super(mensagem);
    this.name = "ErroApi";
    this.status = status;
    this.codigo = codigo;
  }
}

export interface IdentidadeApi {
  userId: string;
  grupos: string[];
}

export const MODO_DADOS: "mock" | "api" =
  import.meta.env.VITE_DATA_MODE === "api" ? "api" : "mock";

export const API_URL: string = import.meta.env.VITE_API_URL ?? "";

export const COGNITO_CLIENT_ID: string = import.meta.env.VITE_COGNITO_CLIENT_ID ?? "";

/**
 * Cliente HTTP conectado aos endpoints do API Gateway + Cognito.
 * Não envia dados individuais sem token JWT válido.
 */
export async function requisicaoHttp<T>(
  caminho: string,
  opcoes: {
    metodo?: "GET" | "POST";
    token?: string;
    body?: unknown;
    baseUrl?: string;
  } = {},
): Promise<T> {
  const urlConfigurada = opcoes.baseUrl ?? import.meta.env.VITE_API_URL ?? API_URL;
  const baseUrl = String(urlConfigurada).replace(/\/+$/, "");
  if (!baseUrl) {
    throw new Error("VITE_API_URL não configurada para o modo api.");
  }
  const headers: Record<string, string> = {
    "content-type": "application/json",
  };
  if (opcoes.token) {
    headers.authorization = `Bearer ${opcoes.token}`;
  }
  let resposta: Response;
  try {
    resposta = await fetch(`${baseUrl}${caminho}`, {
      method: opcoes.metodo ?? "GET",
      headers,
      body: opcoes.body !== undefined ? JSON.stringify(opcoes.body) : undefined,
    });
  } catch {
    throw new Error("Não foi possível conectar ao servidor. Tente novamente.");
  }
  if (!resposta.ok) {
    let codigo: string | undefined;
    let mensagem: string | undefined;
    try {
      const corpo = (await resposta.json()) as {
        codigo?: unknown;
        mensagem?: unknown;
        erro?: unknown;
      };
      if (typeof corpo.codigo === "string") codigo = corpo.codigo;
      if (typeof corpo.mensagem === "string" && corpo.mensagem.trim()) {
        mensagem = corpo.mensagem.trim();
      } else if (typeof corpo.erro === "string" && corpo.erro.trim()) {
        mensagem = corpo.erro.trim();
      }
    } catch {
      // mantém mensagem genérica se o corpo não for JSON
    }
    throw new ErroApi(
      mensagem ?? `Erro ao comunicar com o servidor (${resposta.status}).`,
      resposta.status,
      codigo,
    );
  }
  return (await resposta.json()) as T;
}

export async function obterIdentidade(token: string, baseUrl?: string): Promise<IdentidadeApi> {
  return requisicaoHttp<IdentidadeApi>("/eu", { token, baseUrl });
}
