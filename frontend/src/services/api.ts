import type {
  CenarioDemo,
  CompraDetalhe,
  DadosNovaAutorizacao,
  FarmaciaCatalogo,
  IndicadoresOperadora,
  ProdutoCatalogo,
  ResumoPaciente,
  SessaoUsuario,
} from "../domain/types";

export interface AuthService {
  entrar(email: string, senha: string, codigoMfa: string): Promise<SessaoUsuario>;
  sair(): Promise<void>;
}

export interface PacienteService {
  obterResumo(): Promise<ResumoPaciente>;
  listarCompras(): Promise<CompraDetalhe[]>;
  obterCompra(id: string): Promise<CompraDetalhe | null>;
  listarProdutos(): Promise<ProdutoCatalogo[]>;
  listarFarmacias(): Promise<FarmaciaCatalogo[]>;
  enviarRecado(mensagem: string): Promise<ResumoPaciente>;
  aprovarPendencia(excecaoId: string, codigoMfa: string): Promise<CompraDetalhe>;
  recusarPendencia(excecaoId: string): Promise<ResumoPaciente>;
  limparAvisoSemCompra(): Promise<ResumoPaciente>;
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

export interface IdentidadeApi {
  userId: string;
  grupos: string[];
}

export const MODO_DADOS: "mock" | "api" =
  import.meta.env.VITE_DATA_MODE === "api" ? "api" : "mock";

export const API_URL: string = import.meta.env.VITE_API_URL ?? "";

export const COGNITO_CLIENT_ID: string = import.meta.env.VITE_COGNITO_CLIENT_ID ?? "";

/**
 * Cliente HTTP preparado para plugar nos endpoints da frente 1 (API Gateway + Cognito).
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
  const baseUrl = (opcoes.baseUrl ?? API_URL).replace(/\/+$/, "");
  if (!baseUrl) {
    throw new Error("VITE_API_URL não configurada para o modo api.");
  }
  const headers: Record<string, string> = {
    "content-type": "application/json",
  };
  if (opcoes.token) {
    headers.authorization = `Bearer ${opcoes.token}`;
  }
  const resposta = await fetch(`${baseUrl}${caminho}`, {
    method: opcoes.metodo ?? "GET",
    headers,
    body: opcoes.body ? JSON.stringify(opcoes.body) : undefined,
  });
  if (!resposta.ok) {
    throw new Error(`Erro ao comunicar com o servidor (${resposta.status}).`);
  }
  return (await resposta.json()) as T;
}

export async function obterIdentidade(token: string, baseUrl?: string): Promise<IdentidadeApi> {
  return requisicaoHttp<IdentidadeApi>("/eu", { token, baseUrl });
}
