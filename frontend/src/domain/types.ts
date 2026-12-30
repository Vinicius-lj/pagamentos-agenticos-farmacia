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
  preferencia: string;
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

export interface MesAgregado {
  mes: string;
  diasSemRemedioManual: number;
  diasSemRemedioContinuo: number;
}

export interface RegiaoBruta {
  regiao: string;
  pacientes: number;
  diasSemRemedioMes: number;
}

export interface RegiaoProtegida {
  regiao: string;
  oculta: boolean;
  pacientes: number | null;
  diasSemRemedioMes: number | null;
}

export interface IndicadoresOperadora {
  periodoTexto: string;
  dadosSimulados: true;
  populacaoSimulada: number;
  totalCompras: number;
  diasSemRemedioManualMes: number;
  diasSemRemedioContinuoMes: number;
  gastoMedioManualCentavos: number;
  gastoMedioContinuoCentavos: number;
  evolucaoMensal: MesAgregado[];
  regioes: RegiaoProtegida[];
}
