export type PerfilUsuario = "paciente" | "operadora";

/** Espelha `continuo.compras.modelos.Situacao`. */
export type SituacaoCompra =
  | "RESERVADA"
  | "PAGAMENTO_PENDENTE"
  | "PAGAMENTO_INCERTO"
  | "CONFIRMADA"
  | "PENDENCIA"
  | "LIBERADA";

export type SituacaoMandato = "ATIVO" | "REVOGADO" | "ESGOTADO";

export interface SessaoUsuario {
  userId: string;
  email: string;
  nome: string;
  perfil: PerfilUsuario;
  token: string;
}

export interface ProdutoCatalogo {
  sku: string;
  titulo: string;
  laboratorio: string;
  principioAtivo: string;
  dosagemMg: number;
  forma: string;
  quantidade: number;
  generico: boolean;
  retencaoReceita: boolean;
}

export interface FarmaciaCatalogo {
  farmaciaId: string;
  nome: string;
}

export interface MandatoAtivo {
  mandateId: string;
  situacao: SituacaoMandato;
  produtoTitulo: string;
  principioAtivo: string;
  dosagemMg: number;
  forma: string;
  quantidade: number;
  aceitaGenerico: boolean;
  farmacias: FarmaciaCatalogo[];
  consumoDiario: number;
  estoqueInicial: number;
  maxPorCompraCentavos: number;
  maxTotalCentavos: number;
  maxCompras: number;
  intervaloMinimoDias: number;
  totalGastoCentavos: number;
  quantidadeCompras: number;
  validoAteTexto: string;
  preferencia: string;
}

export interface EstoqueCasa {
  comprimidos: number;
  consumoDiario: number;
  medidoEm: string;
  proximaVerificacaoTexto: string;
}

export interface ExcecaoPendente {
  excecaoId: string;
  tipo: "APROVACAO" | "DECISAO" | "NOVO_MANDATO";
  situacao: "PENDENTE" | "APROVADA" | "RECUSADA";
  mandateId: string;
  ciclo: string;
  farmacia: string;
  titulo: string;
  quantidade: number;
  /** Opcionais até a frente 2 expor o detalhamento separado fora do JWT. */
  precoCentavos?: number;
  freteCentavos?: number;
  valorCentavos: number;
  limitePorCompraCentavos: number;
  prazoEntregaDias: number;
  motivo: string;
}

export interface EtapaCompra {
  label: string;
  concluida: boolean;
  atual?: boolean;
}

export interface CompraDetalhe {
  id: string;
  mandateId: string;
  ciclo: string;
  codigoPedido: string;
  dataTexto: string;
  situacao: SituacaoCompra;
  farmacia: string;
  produtoTitulo: string;
  quantidade: number;
  /** Opcionais caso o endpoint `_resumo` ainda retorne apenas `valorCentavos`. */
  precoCentavos?: number;
  freteCentavos?: number;
  valorCentavos: number;
  entregaPrevistaTexto: string;
  entregueEmTexto?: string;
  justificativa: string;
  transacao?: string;
  exploradorUrl?: string;
  etapas: EtapaCompra[];
  exemploIndependente?: boolean;
}

export interface DadosNovaAutorizacao {
  sku: string;
  aceitaGenerico: boolean;
  farmaciaIds: string[];
  consumoDiario: number;
  comprimidosEmCasa: number;
  maxPorCompraCentavos: number;
  maxTotalCentavos: number;
  maxCompras: number;
  validoAteTexto: string;
  validoAteIso?: string;
  preferencia: string;
}

export interface PedidoMandatoApi {
  sku: string;
  titulo: string;
  principioAtivo: string;
  dosagemMg: number;
  forma: string;
  quantidade: number;
  aceitaGenerico: boolean;
  produtosAceitos: Array<{ sku: string; titulo: string; laboratorio: string }>;
  farmacias: FarmaciaCatalogo[];
  consumoDiario: number;
  comprimidosEmCasa: number;
  maxPorCompraCentavos: number;
  maxTotalCentavos: number;
  maxCompras: number;
  intervaloMinimoDias: number;
  validoAte: string;
  preferencia: string;
}

export interface RascunhoAutorizacao {
  mandateId: string;
  resumo: string;
  pedido: PedidoMandatoApi;
}

export interface ResumoPaciente {
  nome: string;
  mandato: MandatoAtivo | null;
  estoque: EstoqueCasa | null;
  pendencia: ExcecaoPendente | null;
  ultimaCompra: CompraDetalhe | null;
  ultimaDecisaoSemCompra?: {
    totalCentavos: number;
    limiteCentavos: number;
  } | null;
  recadoEnviado: string | null;
  autorizacaoRecemCriada?: boolean;
}

export type CenarioDemo = "padrao" | "sem_autorizacao" | "esgotada";

export interface MetricaFaixa {
  media: number;
  minimo: number;
  maximo: number;
}

export interface MesAgregado {
  mes: string;
  diasSemRemedioManual: number;
  diasSemRemedioContinuo: number;
}

export interface RegiaoProtegida {
  regiao: string;
  oculta: boolean;
  pacientes: number | null;
  pctAderentesManual: number | null;
  pctAderentesContinuo: number | null;
  diasSemRemedioManualMes: number | null;
  diasSemRemedioContinuoMes: number | null;
}

export interface ParametrosCenario {
  propPontual: number;
  propAtrasoCurto: number;
  propAbandono: number;
  limitePorCompraCentavos: number;
  multiplicadorPreco: number;
  probFaltaAlfa: number;
  probFaltaBeta: number;
  acrescimoPrazoDias: number;
  probAprovarExcecao: number;
  atrasoAprovacaoMin: number;
  atrasoAprovacaoMax: number;
  probRevogacao6m: number;
  probDesistencia6m: number;
  probFalhaEntrega: number;
}

export interface CenarioSensibilidade {
  id: string;
  titulo: string;
  descricao: string;
  desfavoravelAoContinuo: boolean;
  parametros: ParametrosCenario;
  pctAderentesManual: MetricaFaixa;
  pctAderentesContinuo: MetricaFaixa;
  diasSemRemedioManualMes: MetricaFaixa;
  diasSemRemedioContinuoMes: MetricaFaixa;
  gastoMedioManualCentavos: MetricaFaixa;
  gastoMedioContinuoCentavos: MetricaFaixa;
  gastoTotalPacienteManualCentavos: MetricaFaixa;
  gastoTotalPacienteContinuoCentavos: MetricaFaixa;
  viabilidadePadrao: EstimativaViabilidade;
}

export interface PremissasViabilidade {
  pacientes: number;
  mensalidadeReais: number;
  custoInternacaoReais: number;
  taxaInternacaoAnual: number;
  reducaoEsperada: number;
}

export interface EstimativaViabilidade {
  ehEstimativa: true;
  ganhoAderencia: number;
  internacoesEvitadasAno: number;
  economiaAnualReais: number;
  custoProgramaAnualReais: number;
  saldoAnualReais: number;
  internacoesEquilibrioAno: number | null;
  internacoesEquilibrioMes: number | null;
  reducaoEquilibrio: number | null;
  mensalidadeEquilibrioReais: number | null;
}

export interface HipotesesSimulacao {
  coorteFixa: boolean;
  totalRegioes: number;
  regioesOcultas: number;
  notaAlteracaoBase: string;
  justificativaAbandono: string;
  compraPropriaAposRecusa: boolean;
  descricaoCompraPropria: string;
  propPontualBase: number;
  propAtrasoCurtoBase: number;
  propAbandonoBase: number;
  diasAbandonoMin: number;
  diasAbandonoMax: number;
  diasAtrasoCurtoMin: number;
  diasAtrasoCurtoMax: number;
  intervaloMinimoDias: number;
  gatilhoContinuoDias: number;
  limitePorCompraCentavosBase: number;
  probRevogacao6m: number;
  probDesistencia6m: number;
  probFalhaEntrega: number;
}

export interface IndicadoresOperadora {
  periodoTexto: string;
  dadosSimulados: boolean;
  usaLlm: boolean;
  metodoNota: string;
  populacaoSimulada: number;
  horizonteDias: number;
  totalMeses: number;
  quantidadeSeeds: number;
  limiarAdesaoPercentual: number;
  minimoPacientesVisivel: number;
  totalCompras: number;
  totalComprasManualMedia: number;
  totalComprasContinuoMedia: number;
  pctAderentesManual: MetricaFaixa;
  pctAderentesContinuo: MetricaFaixa;
  diasSemRemedioManualMes: MetricaFaixa;
  diasSemRemedioContinuoMes: MetricaFaixa;
  gastoMedioManualCentavos: MetricaFaixa;
  gastoMedioContinuoCentavos: MetricaFaixa;
  gastoTotalPacienteManualCentavos: MetricaFaixa;
  gastoTotalPacienteContinuoCentavos: MetricaFaixa;
  estoqueInicialMedioComprimidos: number;
  estoqueFinalMedioManualComprimidos: number;
  estoqueFinalMedioContinuoComprimidos: number;
  pedidosEmTransitoFimManualMedia: number;
  pedidosEmTransitoFimContinuoMedia: number;
  comprimidosEntreguesMedioManual: number;
  comprimidosEntreguesMedioContinuo: number;
  comprimidosConsumidosMedioManual: number;
  comprimidosConsumidosMedioContinuo: number;
  revogacoesContinuoMedia: number;
  desistenciasContinuoMedia: number;
  falhasEntregaContinuoMedia: number;
  explicacaoCompras: string;
  limitacoes: string[];
  evolucaoMensal: MesAgregado[];
  regioes: RegiaoProtegida[];
  sensibilidade: CenarioSensibilidade[];
  hipoteses: HipotesesSimulacao;
  viabilidadePadrao: {
    ehEstimativa: boolean;
    premissas: PremissasViabilidade;
    resultado: EstimativaViabilidade;
  };
}
