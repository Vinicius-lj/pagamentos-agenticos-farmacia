import { describe, expect, it } from "vitest";
import { calcularEstimativaViabilidade, type EntradaViabilidade } from "./viabilidade";

// Mesmos 4 vetores usados em backend/tests/test_simulacao.py
const VETORES_VIABILIDADE: Array<{
  nome: string;
  entrada: EntradaViabilidade;
  esperado: Record<string, number | null>;
}> = [
  {
    nome: "base_atual_saldo_negativo",
    entrada: {
      pacientes: 1000,
      pctAderentesContinuo: 96.97,
      pctAderentesManual: 71.93,
      mensalidadeReais: 10.0,
      custoInternacaoReais: 8000.0,
      taxaInternacaoAnual: 0.15,
      reducaoEsperada: 0.25,
    },
    esperado: {
      economiaAnualReais: 75120.0,
      custoProgramaAnualReais: 120000.0,
      saldoAnualReais: -44880.0,
      internacoesEvitadasAno: 9.39,
      internacoesEquilibrioAno: 15.0,
      internacoesEquilibrioMes: 1.25,
      mensalidadeEquilibrioReais: 6.26,
    },
  },
  {
    nome: "saldo_positivo_base_anterior",
    entrada: {
      pacientes: 1000,
      pctAderentesContinuo: 96.43,
      pctAderentesManual: 50.4,
      mensalidadeReais: 10.0,
      custoInternacaoReais: 8000.0,
      taxaInternacaoAnual: 0.15,
      reducaoEsperada: 0.25,
    },
    esperado: {
      economiaAnualReais: 138090.0,
      custoProgramaAnualReais: 120000.0,
      saldoAnualReais: 18090.0,
      internacoesEvitadasAno: 17.26125,
      internacoesEquilibrioAno: 15.0,
      internacoesEquilibrioMes: 1.25,
      mensalidadeEquilibrioReais: 11.5075,
    },
  },
  {
    nome: "ponto_equilibrio_exato",
    entrada: {
      pacientes: 1000,
      pctAderentesContinuo: 80.0,
      pctAderentesManual: 50.0,
      mensalidadeReais: 10.0,
      custoInternacaoReais: 8000.0,
      taxaInternacaoAnual: 0.2,
      reducaoEsperada: 0.25,
    },
    esperado: {
      economiaAnualReais: 120000.0,
      custoProgramaAnualReais: 120000.0,
      saldoAnualReais: 0.0,
      internacoesEvitadasAno: 15.0,
      internacoesEquilibrioAno: 15.0,
      internacoesEquilibrioMes: 1.25,
      mensalidadeEquilibrioReais: 10.0,
    },
  },
  {
    nome: "ganho_zero_sem_divisao_por_zero",
    entrada: {
      pacientes: 500,
      pctAderentesContinuo: 50.0,
      pctAderentesManual: 50.0,
      mensalidadeReais: 12.0,
      custoInternacaoReais: 6000.0,
      taxaInternacaoAnual: 0.15,
      reducaoEsperada: 0.25,
    },
    esperado: {
      economiaAnualReais: 0.0,
      custoProgramaAnualReais: 72000.0,
      saldoAnualReais: -72000.0,
      internacoesEvitadasAno: 0.0,
      internacoesEquilibrioAno: 12.0,
      internacoesEquilibrioMes: 1.0,
      reducaoEquilibrio: null,
      mensalidadeEquilibrioReais: 0.0,
    },
  },
];

describe("fórmula anual de viabilidade (estimativa)", () => {
  it("bate com os vetores compartilhados com o backend Python", () => {
    for (const vetor of VETORES_VIABILIDADE) {
      const obtido = calcularEstimativaViabilidade(vetor.entrada);
      expect(obtido.ehEstimativa).toBe(true);
      for (const [chave, esperado] of Object.entries(vetor.esperado)) {
        const valor = obtido[chave as keyof typeof obtido];
        if (esperado === null) {
          expect(valor, `${vetor.nome}.${chave}`).toBeNull();
        } else {
          expect(typeof valor).toBe("number");
          expect(Math.abs((valor as number) - esperado), `${vetor.nome}.${chave}`).toBeLessThan(1e-9);
        }
      }
    }
  });
});
