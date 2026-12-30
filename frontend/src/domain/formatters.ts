import type { CompraDetalhe } from "./types";

const formatadorBrl = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
});

export function formatarMoeda(centavos: number): string {
  return formatadorBrl.format(centavos / 100);
}

export function formatarMoedaCompacta(centavos: number): string {
  if (centavos % 100 === 0) {
    return `R$ ${Math.round(centavos / 100).toLocaleString("pt-BR")}`;
  }
  return formatarMoeda(centavos);
}

export function formatarDecimalPtBr(valor: number): string {
  return valor.toLocaleString("pt-BR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export function calcularDiasRestantes(comprimidos: number, consumoDiario: number): number {
  if (consumoDiario <= 0) return 0;
  return Math.floor(Math.max(comprimidos, 0) / consumoDiario);
}

export type TomBadge = "success" | "info" | "warning" | "danger";

export interface ApresentacaoSituacao {
  rotulo: string;
  tom: TomBadge;
  icone: "check" | "clock" | "warn" | "x";
  valorLista: string;
  permiteNovoPagamento: false;
  mensagemApoio?: string;
}

export function apresentarSituacaoCompra(compra: CompraDetalhe): ApresentacaoSituacao {
  switch (compra.situacao) {
    case "CONFIRMADA":
      if (compra.entregueEmTexto) {
        return {
          rotulo: "Entregue",
          tom: "success",
          icone: "check",
          valorLista: formatarMoeda(compra.valorCentavos),
          permiteNovoPagamento: false,
        };
      }
      return {
        rotulo: "Paga e a caminho",
        tom: "info",
        icone: "clock",
        valorLista: formatarMoeda(compra.valorCentavos),
        permiteNovoPagamento: false,
      };
    case "PAGAMENTO_INCERTO":
    case "PAGAMENTO_PENDENTE":
    case "RESERVADA":
      return {
        rotulo: "Estamos confirmando o pagamento",
        tom: "info",
        icone: "clock",
        valorLista: formatarMoeda(compra.valorCentavos),
        permiteNovoPagamento: false,
        mensagemApoio: "Aguarde a confirmação. Não é preciso pagar de novo.",
      };
    case "PENDENCIA":
      return {
        rotulo: "Precisa de atendimento",
        tom: "warning",
        icone: "warn",
        valorLista: formatarMoeda(compra.valorCentavos),
        permiteNovoPagamento: false,
        mensagemApoio: "O valor foi pago, mas a farmácia recusou o pedido. O caso foi encaminhado ao atendimento.",
      };
    case "LIBERADA":
      return {
        rotulo: "Não concluída",
        tom: "danger",
        icone: "x",
        valorLista: "R$ 0,00 cobrado",
        permiteNovoPagamento: false,
        mensagemApoio: "Nada foi cobrado por esta compra.",
      };
  }
}

export function parseValorReaisParaCentavos(texto: string): number {
  const limpo = texto.replace(/[^\d.,]/g, "").replace(/\./g, "").replace(",", ".");
  const numero = Number.parseFloat(limpo);
  if (!Number.isFinite(numero) || numero <= 0) return 0;
  return Math.round(numero * 100);
}
