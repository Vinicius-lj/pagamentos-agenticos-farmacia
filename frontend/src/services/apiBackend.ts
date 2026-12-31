import type {
  CompraDetalhe,
  DadosNovaAutorizacao,
  EtapaCompra,
  ExcecaoPendente,
  FarmaciaCatalogo,
  IndicadoresOperadora,
  MandatoAtivo,
  PedidoMandatoApi,
  ProdutoCatalogo,
  RascunhoAutorizacao,
  ResumoPaciente,
  SessaoUsuario,
  SituacaoCompra,
  SituacaoMandato,
} from "../domain/types";
import { type OpcoesAprovacao, requisicaoHttp } from "./api";
import type { MockStore } from "./mockBackend";

interface MandatoApiResposta extends PedidoMandatoApi {
  mandateId: string;
  situacao: SituacaoMandato;
  criadoEm?: string | null;
  assinadoEm?: string | null;
  revogadoEm?: string | null;
  proximaConsultaEm?: string | null;
  cicloAtual?: string | null;
  totalGastoCentavos?: number;
  quantidadeCompras?: number;
}

interface EstoqueApiResposta {
  comprimidos: number;
  dias: number;
  consumoDiario: number;
}

interface ExcecaoApiResposta {
  excecaoId: string;
  tipo: ExcecaoPendente["tipo"];
  situacao: ExcecaoPendente["situacao"];
  mandateId: string;
  ciclo: string;
  farmacia?: string;
  titulo?: string;
  quantidade?: number;
  precoCentavos?: number;
  freteCentavos?: number;
  valorCentavos?: number;
  limitePorCompraCentavos?: number;
  prazoEntregaDias?: number;
  motivo?: string;
}

interface CompraApiResposta {
  mandateId: string;
  ciclo: string;
  situacao: SituacaoCompra;
  farmacia?: string;
  titulo?: string;
  laboratorio?: string;
  comprimidos?: number;
  precoCentavos?: number;
  freteCentavos?: number;
  valorCentavos?: number;
  codigo?: string | null;
  justificativa?: string | null;
  transacao?: string | null;
  reservadaEm?: string | null;
  entregaPrevista?: string | null;
  entregueEm?: string | null;
}

export interface PainelApiResposta {
  mandato: MandatoApiResposta | null;
  estoque: EstoqueApiResposta | null;
  pendencia: ExcecaoApiResposta | null;
  compras: CompraApiResposta[];
}

export interface CatalogoApiResposta {
  produtos: ProdutoCatalogo[];
  farmacias: FarmaciaCatalogo[];
}

const EXPLORADOR_BASE_SEPOLIA = "https://sepolia.basescan.org/tx/";

function tentarFormatarData(
  iso: string | null | undefined,
  opcoes: Intl.DateTimeFormatOptions,
  fallback: string,
): string {
  if (!iso) return fallback;
  const data = new Date(iso);
  if (Number.isNaN(data.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat("pt-BR", {
      timeZone: "America/Sao_Paulo",
      ...opcoes,
    }).format(data);
  } catch {
    return new Intl.DateTimeFormat("pt-BR", opcoes).format(data);
  }
}

export function formatarDataLongaPtBr(iso: string | null | undefined, fallback = "A definir"): string {
  return tentarFormatarData(
    iso,
    { day: "numeric", month: "long", year: "numeric" },
    fallback,
  );
}

export function formatarDiaMesPtBr(iso: string | null | undefined, fallback = "A definir"): string {
  return tentarFormatarData(iso, { day: "numeric", month: "long" }, fallback);
}

function construirEtapasCompra(
  situacao: SituacaoCompra,
  entregueEmTexto?: string,
): EtapaCompra[] {
  switch (situacao) {
    case "CONFIRMADA":
      return [
        { label: "Compra dentro das regras", concluida: true },
        { label: "Pagamento confirmado", concluida: true },
        { label: "Pedido aceito pela farmácia", concluida: true },
        entregueEmTexto
          ? { label: `Entregue em ${entregueEmTexto}`, concluida: true, atual: true }
          : { label: "Pedido a caminho", concluida: false, atual: true },
      ];
    case "PENDENCIA":
      return [
        { label: "Compra dentro das regras", concluida: true },
        { label: "Pagamento confirmado", concluida: true },
        { label: "Pedido recusado pela farmácia", concluida: false, atual: true },
      ];
    case "LIBERADA":
      return [
        { label: "Compra dentro das regras", concluida: true },
        { label: "Pagamento não concluído", concluida: false },
        { label: "Nenhum valor foi cobrado", concluida: true, atual: true },
      ];
    case "PAGAMENTO_INCERTO":
    case "PAGAMENTO_PENDENTE":
    case "RESERVADA":
      return [
        { label: "Compra dentro das regras", concluida: true },
        { label: "Solicitação de pagamento enviada", concluida: true },
        { label: "Aguardando confirmação", concluida: false, atual: true },
      ];
  }
}

export function mapearCompraApi(compra: CompraApiResposta): CompraDetalhe {
  const entregueEmTexto = compra.entregueEm
    ? formatarDiaMesPtBr(compra.entregueEm)
    : undefined;
  const transacao = compra.transacao ?? undefined;
  const exploradorUrl =
    transacao && transacao.startsWith("0x")
      ? `${EXPLORADOR_BASE_SEPOLIA}${transacao}`
      : undefined;

  return {
    id: `${compra.mandateId}--${compra.ciclo}`,
    mandateId: compra.mandateId,
    ciclo: compra.ciclo,
    codigoPedido: compra.codigo || `Ciclo ${compra.ciclo}`,
    dataTexto: formatarDiaMesPtBr(compra.reservadaEm, "Recente"),
    situacao: compra.situacao,
    farmacia: compra.farmacia || "Farmácia autorizada",
    produtoTitulo: compra.titulo || "Medicamento autorizado",
    quantidade: compra.comprimidos ?? 0,
    precoCentavos: compra.precoCentavos,
    freteCentavos: compra.freteCentavos,
    valorCentavos: compra.valorCentavos ?? 0,
    entregaPrevistaTexto:
      compra.situacao === "LIBERADA"
        ? "Sem entrega: pedido não concluído"
        : compra.situacao === "PENDENCIA"
          ? "Sem previsão: pedido recusado"
          : formatarDiaMesPtBr(compra.entregaPrevista, "A definir após confirmação"),
    entregueEmTexto,
    justificativa: compra.justificativa || "Compra registrada pela reposição automática.",
    transacao,
    exploradorUrl,
    etapas: construirEtapasCompra(compra.situacao, entregueEmTexto),
  };
}

export function mapearMandatoApi(mandato: MandatoApiResposta): MandatoAtivo {
  return {
    mandateId: mandato.mandateId,
    situacao: mandato.situacao,
    produtoTitulo: mandato.titulo,
    principioAtivo: mandato.principioAtivo,
    dosagemMg: mandato.dosagemMg,
    forma: mandato.forma,
    quantidade: mandato.quantidade,
    aceitaGenerico: mandato.aceitaGenerico,
    farmacias: mandato.farmacias,
    consumoDiario: mandato.consumoDiario,
    estoqueInicial: mandato.comprimidosEmCasa,
    maxPorCompraCentavos: mandato.maxPorCompraCentavos,
    maxTotalCentavos: mandato.maxTotalCentavos,
    maxCompras: mandato.maxCompras,
    intervaloMinimoDias: mandato.intervaloMinimoDias,
    totalGastoCentavos: mandato.totalGastoCentavos ?? 0,
    quantidadeCompras: mandato.quantidadeCompras ?? 0,
    validoAteTexto: formatarDataLongaPtBr(mandato.validoAte),
    preferencia: mandato.preferencia?.trim() ? mandato.preferencia : "Nenhuma",
  };
}

export function mapearExcecaoApi(
  excecao: ExcecaoApiResposta,
  mandato?: MandatoApiResposta | null,
): ExcecaoPendente {
  return {
    excecaoId: excecao.excecaoId,
    tipo: excecao.tipo,
    situacao: excecao.situacao,
    mandateId: excecao.mandateId,
    ciclo: excecao.ciclo,
    farmacia: excecao.farmacia ?? "",
    titulo: excecao.titulo ?? mandato?.titulo ?? "",
    quantidade: excecao.quantidade ?? mandato?.quantidade ?? 0,
    precoCentavos: excecao.precoCentavos,
    freteCentavos: excecao.freteCentavos,
    valorCentavos: excecao.valorCentavos ?? 0,
    limitePorCompraCentavos:
      excecao.limitePorCompraCentavos ?? mandato?.maxPorCompraCentavos ?? 0,
    prazoEntregaDias: excecao.prazoEntregaDias ?? 0,
    motivo: excecao.motivo ?? "",
  };
}

export function mapearPainelParaResumo(
  painel: PainelApiResposta,
  nomeSessao: string,
): ResumoPaciente {
  const compras = (painel.compras ?? []).map(mapearCompraApi);
  const mandato = painel.mandato ? mapearMandatoApi(painel.mandato) : null;
  const estoque = painel.estoque
    ? {
        comprimidos: painel.estoque.comprimidos,
        consumoDiario: painel.estoque.consumoDiario,
        medidoEm: "",
        proximaVerificacaoTexto: formatarDataLongaPtBr(
          painel.mandato?.proximaConsultaEm,
          "A definir",
        ),
      }
    : null;
  const pendencia = painel.pendencia
    ? mapearExcecaoApi(painel.pendencia, painel.mandato)
    : null;

  return {
    nome: nomeSessao,
    mandato,
    estoque,
    pendencia,
    ultimaCompra: compras[0] ?? null,
    ultimaDecisaoSemCompra: null,
    recadoEnviado: null,
    autorizacaoRecemCriada: false,
  };
}

export interface OpcoesApiStore {
  obterSessao: () => SessaoUsuario | null;
  baseUrl?: string;
}

/**
 * Implementação real de `MockStore` conectada ao API Gateway publicado (modo `api`).
 * Não usa nenhum dado do `mockBackend`.
 */
export function criarApiStore({ obterSessao, baseUrl }: OpcoesApiStore): MockStore {
  let ultimoMandateId: string | null = null;
  let mandatoRecemCriadoId: string | null = null;
  let catalogoCache: CatalogoApiResposta | null = null;

  const exigirSessao = (tokenOverride?: string): { sessao: SessaoUsuario; token: string } => {
    const sessao = obterSessao();
    if (!sessao) {
      throw new Error("Sua sessão expirou. Entre novamente.");
    }
    const token = tokenOverride ?? sessao.token;
    if (!token) {
      throw new Error("Token de acesso ausente. Entre novamente.");
    }
    return { sessao, token };
  };

  const buscarPainel = async (tokenOverride?: string) => {
    const { sessao, token } = exigirSessao(tokenOverride);
    const painel = await requisicaoHttp<PainelApiResposta>("/painel", { token, baseUrl });
    ultimoMandateId = painel.mandato?.mandateId ?? null;
    return { painel, sessao };
  };

  const buscarCatalogo = async () => {
    if (catalogoCache) return catalogoCache;
    const { token } = exigirSessao();
    const catalogo = await requisicaoHttp<CatalogoApiResposta>("/catalogo", { token, baseUrl });
    catalogoCache = catalogo;
    return catalogo;
  };

  const obterMandateIdAtual = async (): Promise<string> => {
    if (ultimoMandateId) return ultimoMandateId;
    const { painel } = await buscarPainel();
    if (!painel.mandato) {
      throw new Error("Você ainda não tem uma autorização ativa.");
    }
    return painel.mandato.mandateId;
  };

  return {
    auth: {
      async entrar() {
        throw new Error("Use entrarComCognito para autenticar no modo api.");
      },
      async sair() {
        ultimoMandateId = null;
        mandatoRecemCriadoId = null;
        catalogoCache = null;
      },
    },
    paciente: {
      async obterResumo() {
        const { painel, sessao } = await buscarPainel();
        const resumo = mapearPainelParaResumo(painel, sessao.nome);
        if (
          mandatoRecemCriadoId &&
          painel.mandato?.mandateId === mandatoRecemCriadoId &&
          painel.mandato.situacao === "ATIVO"
        ) {
          mandatoRecemCriadoId = null;
          return { ...resumo, autorizacaoRecemCriada: true };
        }
        return resumo;
      },
      async listarCompras() {
        const { painel } = await buscarPainel();
        return (painel.compras ?? []).map(mapearCompraApi);
      },
      async obterCompra(id) {
        const { painel } = await buscarPainel();
        const compras = (painel.compras ?? []).map(mapearCompraApi);
        return compras.find((c) => c.id === id || c.codigoPedido === id) ?? null;
      },
      async listarProdutos() {
        const catalogo = await buscarCatalogo();
        return catalogo.produtos;
      },
      async listarFarmacias() {
        const catalogo = await buscarCatalogo();
        return catalogo.farmacias;
      },
      async enviarRecado(mensagem) {
        const mandateId = await obterMandateIdAtual();
        const { token } = exigirSessao();
        const texto = mensagem.trim().slice(0, 500);
        await requisicaoHttp(`/mandatos/${encodeURIComponent(mandateId)}/mensagens`, {
          metodo: "POST",
          token,
          baseUrl,
          body: { mensagem: texto },
        });
        const { painel, sessao } = await buscarPainel();
        return {
          ...mapearPainelParaResumo(painel, sessao.nome),
          recadoEnviado: texto,
        };
      },
      async revisarPendencia(excecaoId) {
        const { token } = exigirSessao();
        const resposta = await requisicaoHttp<ExcecaoApiResposta>("/excecoes/revisao", {
          metodo: "POST",
          token,
          baseUrl,
          body: { excecaoId },
        });
        return mapearExcecaoApi(resposta);
      },
      async aprovarPendencia(excecaoId: string, _codigoMfa: string, opcoes?: OpcoesAprovacao) {
        const { token } = exigirSessao(opcoes?.tokenConfirmacao);
        await requisicaoHttp("/excecoes/aprovacao", {
          metodo: "POST",
          token,
          baseUrl,
          body: {
            excecaoId,
            valorCentavos: opcoes?.valorCentavos,
          },
        });
        return null;
      },
      async recusarPendencia(excecaoId) {
        const { token } = exigirSessao();
        await requisicaoHttp("/excecoes/recusa", {
          metodo: "POST",
          token,
          baseUrl,
          body: { excecaoId },
        });
        const { painel, sessao } = await buscarPainel();
        return mapearPainelParaResumo(painel, sessao.nome);
      },
      async limparAvisoSemCompra() {
        const { painel, sessao } = await buscarPainel();
        return mapearPainelParaResumo(painel, sessao.nome);
      },
      async rascunharAutorizacao(dados: DadosNovaAutorizacao): Promise<RascunhoAutorizacao> {
        const { token } = exigirSessao();
        return requisicaoHttp<RascunhoAutorizacao>("/mandatos", {
          metodo: "POST",
          token,
          baseUrl,
          body: {
            sku: dados.sku,
            aceitaGenerico: dados.aceitaGenerico,
            farmaciaIds: dados.farmaciaIds,
            consumoDiario: dados.consumoDiario,
            comprimidosEmCasa: dados.comprimidosEmCasa,
            maxPorCompraCentavos: dados.maxPorCompraCentavos,
            maxTotalCentavos: dados.maxTotalCentavos,
            maxCompras: dados.maxCompras,
            validoAte: dados.validoAteIso,
            preferencia: dados.preferencia.trim(),
          },
        });
      },
      async assinarAutorizacao(mandateId: string, resumo: string, tokenConfirmacao?: string) {
        const { token } = exigirSessao(tokenConfirmacao);
        await requisicaoHttp(`/mandatos/${encodeURIComponent(mandateId)}/assinatura`, {
          metodo: "POST",
          token,
          baseUrl,
          body: { resumo },
        });
        mandatoRecemCriadoId = mandateId;
        const { painel, sessao } = await buscarPainel(token);
        return {
          ...mapearPainelParaResumo(painel, sessao.nome),
          autorizacaoRecemCriada: true,
        };
      },
      async criarAutorizacao() {
        throw new Error("No modo api, use rascunharAutorizacao e assinarAutorizacao.");
      },
      async desligarAutorizacao() {
        const mandateId = await obterMandateIdAtual();
        const { token } = exigirSessao();
        await requisicaoHttp(`/mandatos/${encodeURIComponent(mandateId)}/revogacao`, {
          metodo: "POST",
          token,
          baseUrl,
          body: {},
        });
        const { painel, sessao } = await buscarPainel();
        return mapearPainelParaResumo(painel, sessao.nome);
      },
      async aplicarCenarioDemo() {
        const { painel, sessao } = await buscarPainel();
        return mapearPainelParaResumo(painel, sessao.nome);
      },
    },
    operadora: {
      async obterIndicadores() {
        const { token } = exigirSessao();
        return requisicaoHttp<IndicadoresOperadora>("/operadora/indicadores", {
          token,
          baseUrl,
        });
      },
    },
  };
}
