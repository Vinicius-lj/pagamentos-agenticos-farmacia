import { describe, expect, it } from "vitest";
import {
  apresentarSituacaoCompra,
  calcularDiasRestantes,
  formatarMoeda,
  parseValorReaisParaCentavos,
} from "./formatters";
import type { CompraDetalhe } from "./types";

const compraBase: CompraDetalhe = {
  id: "1",
  mandateId: "m1",
  ciclo: "2027-06",
  codigoPedido: "CT-1",
  dataTexto: "18 de junho",
  situacao: "CONFIRMADA",
  farmacia: "Farmácia Alfa",
  produtoTitulo: "Medicamento de demonstração",
  quantidade: 30,
  valorCentavos: 3800,
  entregaPrevistaTexto: "19 de junho",
  justificativa: "Menor valor.",
  etapas: [],
};

describe("formatters e estados de compra", () => {
  it("formata moeda em reais a partir de centavos", () => {
    expect(formatarMoeda(3800)).toContain("38,00");
    expect(parseValorReaisParaCentavos("R$ 45,00")).toBe(4500);
  });

  it("calcula dias completos de estoque", () => {
    expect(calcularDiasRestantes(5, 1)).toBe(5);
    expect(calcularDiasRestantes(15, 2)).toBe(7);
    expect(calcularDiasRestantes(0, 1)).toBe(0);
  });

  it("mapeia todos os estados de Situacao sem permitir novo pagamento", () => {
    expect(apresentarSituacaoCompra({ ...compraBase, entregueEmTexto: "22 de maio" }).rotulo).toBe(
      "Entregue",
    );
    expect(apresentarSituacaoCompra(compraBase).rotulo).toBe("Paga e a caminho");
    expect(apresentarSituacaoCompra({ ...compraBase, situacao: "PAGAMENTO_INCERTO" })).toMatchObject({
      rotulo: "Estamos confirmando o pagamento",
      permiteNovoPagamento: false,
    });
    expect(apresentarSituacaoCompra({ ...compraBase, situacao: "PENDENCIA" }).rotulo).toBe(
      "Precisa de atendimento",
    );
    expect(apresentarSituacaoCompra({ ...compraBase, situacao: "LIBERADA" }).valorLista).toBe(
      "R$ 0,00 cobrado",
    );
  });
});
