import { aplicarPrivacidadeRegioes } from "../domain/privacidade";
import type {
  CenarioDemo,
  CompraDetalhe,
  DadosNovaAutorizacao,
  ExcecaoPendente,
  FarmaciaCatalogo,
  IndicadoresOperadora,
  MandatoAtivo,
  ProdutoCatalogo,
  RegiaoBruta,
  ResumoPaciente,
  SessaoUsuario,
} from "../domain/types";
import {
  type AuthService,
  ErroCodigoMfa,
  ErroCredenciais,
  type OperadoraService,
  type PacienteService,
} from "./api";

const CODIGO_DEMO_VALIDO = "123456";
const SENHA_DEMO_VALIDA = "••••••••";
const MANDATO_ID_DEMO = "7f0c6c1e-5b0e-4d53-9a43-0d6f3f1f9a11";

const CONTAS_DEMO: Record<string, Omit<SessaoUsuario, "token">> = {
  "paciente@demo.com": {
    userId: "usr_001",
    email: "paciente@demo.com",
    nome: "Helena",
    perfil: "paciente",
  },
  "operadora@demo.com": {
    userId: "op_demo_001",
    email: "operadora@demo.com",
    nome: "Operadora",
    perfil: "operadora",
  },
};

export const CATALOGO_PRODUTOS_DEMO: ProdutoCatalogo[] = [
  {
    sku: "losartana-50mg-30cp-lab-a",
    titulo: "Medicamento de demonstração · 30 comprimidos",
    laboratorio: "Laboratório A",
    principioAtivo: "losartana potassica",
    dosagemMg: 50,
    forma: "comprimido",
    quantidade: 30,
    generico: true,
    retencaoReceita: false,
  },
  {
    sku: "controlado-demo-30cp",
    titulo: "Medicamento sujeito a retenção de receita (exemplo bloqueado)",
    laboratorio: "Laboratório C",
    principioAtivo: "exemplo controlado",
    dosagemMg: 10,
    forma: "comprimido",
    quantidade: 30,
    generico: false,
    retencaoReceita: true,
  },
];

export const CATALOGO_FARMACIAS_DEMO: FarmaciaCatalogo[] = [
  { farmaciaId: "farmacia-alfa", nome: "Farmácia Alfa" },
  { farmaciaId: "farmacia-beta", nome: "Farmácia Beta" },
];

function criarMandatoPadrao(situacao: MandatoAtivo["situacao"] = "ATIVO"): MandatoAtivo {
  return {
    mandateId: MANDATO_ID_DEMO,
    situacao,
    produtoTitulo: "Medicamento de demonstração",
    principioAtivo: "losartana potassica",
    dosagemMg: 50,
    forma: "comprimido",
    quantidade: 30,
    aceitaGenerico: true,
    farmacias: CATALOGO_FARMACIAS_DEMO,
    consumoDiario: 1,
    estoqueInicial: 16,
    maxPorCompraCentavos: 4500,
    maxTotalCentavos: 54000,
    maxCompras: situacao === "ESGOTADO" ? 12 : 12,
    intervaloMinimoDias: 25,
    totalGastoCentavos: situacao === "ESGOTADO" ? 45600 : 11400,
    quantidadeCompras: situacao === "ESGOTADO" ? 12 : 3,
    validoAteTexto: "18 de junho do próximo ano",
    preferencia: "Ex.: prefiro entrega à tarde",
  };
}

function criarPendenciaPadrao(): ExcecaoPendente {
  return {
    excecaoId: `${MANDATO_ID_DEMO}#2027-06#farmacia-beta|losartana-50mg-30cp-lab-b#5200`,
    tipo: "APROVACAO",
    situacao: "PENDENTE",
    mandateId: MANDATO_ID_DEMO,
    ciclo: "2027-06",
    farmacia: "Farmácia Beta",
    titulo: "Medicamento de demonstração",
    quantidade: 30,
    precoCentavos: 4300,
    freteCentavos: 900,
    valorCentavos: 5200,
    limitePorCompraCentavos: 4500,
    prazoEntregaDias: 1,
    motivo: "A Farmácia Beta pode entregar por R$ 52,00, com frete. Seu limite é R$ 45,00.",
  };
}

function criarComprasIniciais(): CompraDetalhe[] {
  return [
    {
      id: "CT-0521-038",
      mandateId: MANDATO_ID_DEMO,
      ciclo: "2027-05",
      codigoPedido: "CT-0521-038",
      dataTexto: "21 de maio",
      situacao: "CONFIRMADA",
      farmacia: "Farmácia Alfa",
      produtoTitulo: "Medicamento de demonstração",
      quantidade: 30,
      precoCentavos: 3200,
      freteCentavos: 600,
      valorCentavos: 3800,
      entregaPrevistaTexto: "22 de maio, até as 18h",
      entregueEmTexto: "22 de maio",
      justificativa: "A Farmácia Alfa apresentou o menor valor total entre as ofertas elegíveis.",
      transacao: "0x9f4a8e21b3d07c55a14f6d99e2c1b0a7d84e3f1289b0a3d5e7f1c2b4a690c82e",
      exploradorUrl:
        "https://sepolia.basescan.org/tx/0x9f4a8e21b3d07c55a14f6d99e2c1b0a7d84e3f1289b0a3d5e7f1c2b4a690c82e",
      etapas: [
        { label: "Compra dentro das regras", concluida: true },
        { label: "Pagamento confirmado", concluida: true },
        { label: "Pedido enviado", concluida: true },
        { label: "Entregue em 22 de maio", concluida: true, atual: true },
      ],
    },
    {
      id: "CT-0618-041",
      mandateId: MANDATO_ID_DEMO,
      ciclo: "2027-06-ex1",
      codigoPedido: "CT-0618-041",
      dataTexto: "18 de junho",
      situacao: "PAGAMENTO_INCERTO",
      farmacia: "Farmácia Alfa",
      produtoTitulo: "Medicamento de demonstração",
      quantidade: 30,
      precoCentavos: 3500,
      freteCentavos: 600,
      valorCentavos: 4100,
      entregaPrevistaTexto: "A definir após confirmação",
      justificativa: "A oferta estava dentro dos limites e do prazo para repor o estoque.",
      etapas: [
        { label: "Compra dentro das regras", concluida: true },
        { label: "Solicitação de pagamento enviada", concluida: true },
        { label: "Aguardando confirmação", concluida: false, atual: true },
      ],
      exemploIndependente: true,
    },
    {
      id: "CT-0617-040",
      mandateId: MANDATO_ID_DEMO,
      ciclo: "2027-06-ex2",
      codigoPedido: "CT-0617-040",
      dataTexto: "17 de junho",
      situacao: "PENDENCIA",
      farmacia: "Farmácia Beta",
      produtoTitulo: "Medicamento de demonstração",
      quantidade: 30,
      precoCentavos: 3300,
      freteCentavos: 700,
      valorCentavos: 4000,
      entregaPrevistaTexto: "Sem previsão: pedido recusado",
      justificativa:
        "A oferta respeitava os limites, mas a farmácia recusou o pedido depois do pagamento.",
      transacao: "0x4c18d9f02a7b63e5c91f4820b7e3d6a91c50f2b8d74e31a9c0f5e6d2b8a14711",
      exploradorUrl:
        "https://sepolia.basescan.org/tx/0x4c18d9f02a7b63e5c91f4820b7e3d6a91c50f2b8d74e31a9c0f5e6d2b8a14711",
      etapas: [
        { label: "Compra dentro das regras", concluida: true },
        { label: "Pagamento confirmado", concluida: true },
        { label: "Pedido recusado pela farmácia", concluida: false, atual: true },
      ],
      exemploIndependente: true,
    },
    {
      id: "CT-0615-037",
      mandateId: MANDATO_ID_DEMO,
      ciclo: "2027-06-ex3",
      codigoPedido: "CT-0615-037",
      dataTexto: "15 de junho",
      situacao: "LIBERADA",
      farmacia: "Farmácia Alfa",
      produtoTitulo: "Medicamento de demonstração",
      quantidade: 30,
      precoCentavos: 3100,
      freteCentavos: 600,
      valorCentavos: 3700,
      entregaPrevistaTexto: "Sem entrega: pedido não concluído",
      justificativa: "A oferta respeitava os limites, mas o pagamento não foi concluído.",
      etapas: [
        { label: "Compra dentro das regras", concluida: true },
        { label: "Pagamento não concluído", concluida: false },
        { label: "Nenhum valor foi cobrado", concluida: true, atual: true },
      ],
      exemploIndependente: true,
    },
  ];
}

const REGIOES_SIMULADAS_BRUTAS: RegiaoBruta[] = [
  { regiao: "Sudeste", pacientes: 56, diasSemRemedioMes: 1.12 },
  { regiao: "Nordeste", pacientes: 19, diasSemRemedioMes: 0.62 },
  { regiao: "Norte", pacientes: 7, diasSemRemedioMes: 1.45 },
  { regiao: "Sul", pacientes: 8, diasSemRemedioMes: 0.91 },
];

export interface MockStore {
  auth: AuthService;
  paciente: PacienteService;
  operadora: OperadoraService;
}

export function criarMockStore(): MockStore {
  let estado: ResumoPaciente = {
    nome: "Helena",
    mandato: criarMandatoPadrao("ATIVO"),
    estoque: {
      comprimidos: 5,
      consumoDiario: 1,
      medidoEm: "2027-06-18T12:00:00Z",
      proximaVerificacaoTexto: "Amanhã, 19 de junho",
    },
    pendencia: criarPendenciaPadrao(),
    ultimaCompra: null,
    ultimaDecisaoSemCompra: null,
    recadoEnviado: null,
    autorizacaoRecemCriada: false,
  };
  let compras: CompraDetalhe[] = criarComprasIniciais();
  estado.ultimaCompra = compras[0] ?? null;

  const clonarResumo = (): ResumoPaciente => ({
    ...estado,
    mandato: estado.mandato ? { ...estado.mandato } : null,
    estoque: estado.estoque ? { ...estado.estoque } : null,
    pendencia: estado.pendencia ? { ...estado.pendencia } : null,
    ultimaCompra: estado.ultimaCompra ? { ...estado.ultimaCompra } : null,
    ultimaDecisaoSemCompra: estado.ultimaDecisaoSemCompra
      ? { ...estado.ultimaDecisaoSemCompra }
      : null,
  });

  const auth: AuthService = {
    async entrar(email, senha, codigoMfa) {
      const emailNormalizado = email.trim().toLowerCase();
      const conta = CONTAS_DEMO[emailNormalizado];
      if (!conta || senha !== SENHA_DEMO_VALIDA) {
        throw new ErroCredenciais("E-mail ou senha incorretos.");
      }
      if (codigoMfa.trim() !== CODIGO_DEMO_VALIDO) {
        throw new ErroCodigoMfa("Use o código de teste 123456 e tente novamente.");
      }
      return {
        ...conta,
        token: "sessao-demo",
      };
    },
    async sair() {
      return;
    },
  };

  const paciente: PacienteService = {
    async obterResumo() {
      return clonarResumo();
    },
    async listarCompras() {
      return compras.map((c) => ({ ...c, etapas: c.etapas.map((e) => ({ ...e })) }));
    },
    async obterCompra(id) {
      const encontrada = compras.find((c) => c.id === id);
      return encontrada
        ? { ...encontrada, etapas: encontrada.etapas.map((e) => ({ ...e })) }
        : null;
    },
    async listarProdutos() {
      return [...CATALOGO_PRODUTOS_DEMO];
    },
    async listarFarmacias() {
      return [...CATALOGO_FARMACIAS_DEMO];
    },
    async enviarRecado(mensagem) {
      estado = {
        ...estado,
        recadoEnviado: mensagem.trim().slice(0, 500),
      };
      return clonarResumo();
    },
    async aprovarPendencia(excecaoId, codigoMfa) {
      if (codigoMfa.trim() !== CODIGO_DEMO_VALIDO) {
        throw new ErroCodigoMfa("Código incorreto");
      }
      const pendencia = estado.pendencia;
      if (!pendencia || pendencia.excecaoId !== excecaoId) {
        throw new Error("Aprovação não está mais disponível.");
      }
      if (pendencia.tipo !== "APROVACAO") {
        throw new Error("Esta pendência não pode ser aprovada. Crie uma nova autorização.");
      }
      const novaCompra: CompraDetalhe = {
        id: "CT-0618-052",
        mandateId: pendencia.mandateId,
        ciclo: pendencia.ciclo,
        codigoPedido: "CT-0618-052",
        dataTexto: "18 de junho",
        situacao: "CONFIRMADA",
        farmacia: pendencia.farmacia,
        produtoTitulo: pendencia.titulo,
        quantidade: pendencia.quantidade,
        precoCentavos: pendencia.precoCentavos,
        freteCentavos: pendencia.freteCentavos,
        valorCentavos: pendencia.valorCentavos,
        entregaPrevistaTexto: "19 de junho, até as 18h",
        justificativa:
          "A Farmácia Beta atendia ao prazo de entrega. Você aprovou o valor acima do limite.",
        transacao: "0x7e2f4b8019ac5d348f012bc9e7d45123a89c0e6f54d1b3c7e9a0f24518c3d902",
        exploradorUrl:
          "https://sepolia.basescan.org/tx/0x7e2f4b8019ac5d348f012bc9e7d45123a89c0e6f54d1b3c7e9a0f24518c3d902",
        etapas: [
          { label: "Compra aprovada", concluida: true },
          { label: "Pagamento confirmado", concluida: true },
          { label: "Pedido aceito pela farmácia", concluida: true },
          { label: "Pedido a caminho", concluida: false, atual: true },
        ],
      };
      compras = [novaCompra, ...compras];
      estado = {
        ...estado,
        pendencia: null,
        ultimaCompra: novaCompra,
        ultimaDecisaoSemCompra: null,
        mandato: estado.mandato
          ? {
              ...estado.mandato,
              totalGastoCentavos: estado.mandato.totalGastoCentavos + pendencia.valorCentavos,
              quantidadeCompras: estado.mandato.quantidadeCompras + 1,
            }
          : null,
      };
      return { ...novaCompra };
    },
    async recusarPendencia(excecaoId) {
      const pendencia = estado.pendencia;
      if (pendencia && pendencia.excecaoId === excecaoId) {
        estado = {
          ...estado,
          pendencia: null,
          ultimaDecisaoSemCompra: {
            totalCentavos: pendencia.valorCentavos,
            limiteCentavos: pendencia.limitePorCompraCentavos,
          },
        };
      }
      return clonarResumo();
    },
    async limparAvisoSemCompra() {
      estado = { ...estado, ultimaDecisaoSemCompra: null };
      return clonarResumo();
    },
    async criarAutorizacao(dados: DadosNovaAutorizacao, codigoMfa: string) {
      if (codigoMfa.trim() !== CODIGO_DEMO_VALIDO) {
        throw new ErroCodigoMfa("Código incorreto");
      }
      const produto = CATALOGO_PRODUTOS_DEMO.find((p) => p.sku === dados.sku);
      if (!produto || produto.retencaoReceita) {
        throw new Error("Este medicamento não pode ser incluído na reposição automática.");
      }
      const farmacias = CATALOGO_FARMACIAS_DEMO.filter((f) =>
        dados.farmaciaIds.includes(f.farmaciaId),
      );
      estado = {
        ...estado,
        mandato: {
          mandateId: MANDATO_ID_DEMO,
          situacao: "ATIVO",
          produtoTitulo: produto.titulo.split(" · ")[0] ?? produto.titulo,
          principioAtivo: produto.principioAtivo,
          dosagemMg: produto.dosagemMg,
          forma: produto.forma,
          quantidade: produto.quantidade,
          aceitaGenerico: dados.aceitaGenerico,
          farmacias: farmacias.length > 0 ? farmacias : CATALOGO_FARMACIAS_DEMO,
          consumoDiario: dados.consumoDiario,
          estoqueInicial: dados.comprimidosEmCasa,
          maxPorCompraCentavos: dados.maxPorCompraCentavos,
          maxTotalCentavos: dados.maxTotalCentavos,
          maxCompras: dados.maxCompras,
          intervaloMinimoDias: 25,
          totalGastoCentavos: 0,
          quantidadeCompras: 0,
          validoAteTexto: dados.validoAteTexto,
          preferencia: dados.preferencia || "Sem preferência informada",
        },
        estoque: {
          comprimidos: dados.comprimidosEmCasa,
          consumoDiario: dados.consumoDiario,
          medidoEm: "2027-06-18T12:00:00Z",
          proximaVerificacaoTexto: "Amanhã, 19 de junho",
        },
        pendencia: null,
        ultimaDecisaoSemCompra: null,
        autorizacaoRecemCriada: true,
      };
      return clonarResumo();
    },
    async desligarAutorizacao() {
      if (estado.mandato) {
        estado = {
          ...estado,
          mandato: { ...estado.mandato, situacao: "REVOGADO" },
          pendencia: null,
        };
      }
      return clonarResumo();
    },
    async aplicarCenarioDemo(cenario: CenarioDemo) {
      if (cenario === "sem_autorizacao") {
        estado = {
          ...estado,
          mandato: null,
          estoque: null,
          pendencia: null,
          ultimaDecisaoSemCompra: null,
          autorizacaoRecemCriada: false,
        };
      } else if (cenario === "esgotada") {
        estado = {
          ...estado,
          mandato: criarMandatoPadrao("ESGOTADO"),
          pendencia: {
            excecaoId: `${MANDATO_ID_DEMO}#2027-06#NOVO_MANDATO`,
            tipo: "NOVO_MANDATO",
            situacao: "PENDENTE",
            mandateId: MANDATO_ID_DEMO,
            ciclo: "2027-06",
            farmacia: "",
            titulo: "Medicamento de demonstração",
            quantidade: 30,
            valorCentavos: 0,
            limitePorCompraCentavos: 4500,
            prazoEntregaDias: 0,
            motivo: "Sua autorização já atingiu o número máximo de compras.",
          },
          ultimaDecisaoSemCompra: null,
          autorizacaoRecemCriada: false,
        };
      } else {
        compras = criarComprasIniciais();
        estado = {
          nome: "Helena",
          mandato: criarMandatoPadrao("ATIVO"),
          estoque: {
            comprimidos: 5,
            consumoDiario: 1,
            medidoEm: "2027-06-18T12:00:00Z",
            proximaVerificacaoTexto: "Amanhã, 19 de junho",
          },
          pendencia: criarPendenciaPadrao(),
          ultimaCompra: compras[0] ?? null,
          ultimaDecisaoSemCompra: null,
          recadoEnviado: null,
          autorizacaoRecemCriada: false,
        };
      }
      return clonarResumo();
    },
  };

  const operadora: OperadoraService = {
    async obterIndicadores(): Promise<IndicadoresOperadora> {
      return {
        periodoTexto: "Seis meses (simulação)",
        dadosSimulados: true,
        populacaoSimulada: 100,
        totalCompras: 607,
        diasSemRemedioManualMes: 97,
        diasSemRemedioContinuoMes: 0.4,
        gastoMedioManualCentavos: 3823,
        gastoMedioContinuoCentavos: 3443,
        evolucaoMensal: [
          { mes: "Jan", diasSemRemedioManual: 82, diasSemRemedioContinuo: 0 },
          { mes: "Fev", diasSemRemedioManual: 118, diasSemRemedioContinuo: 1 },
          { mes: "Mar", diasSemRemedioManual: 111, diasSemRemedioContinuo: 0 },
          { mes: "Abr", diasSemRemedioManual: 92, diasSemRemedioContinuo: 1 },
          { mes: "Mai", diasSemRemedioManual: 88, diasSemRemedioContinuo: 0 },
          { mes: "Jun", diasSemRemedioManual: 91, diasSemRemedioContinuo: 0 },
        ],
        regioes: aplicarPrivacidadeRegioes(REGIOES_SIMULADAS_BRUTAS),
      };
    },
  };

  return { auth, paciente, operadora };
}
