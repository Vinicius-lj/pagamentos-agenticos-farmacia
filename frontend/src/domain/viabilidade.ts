import type { EstimativaViabilidade } from "./types";

export interface EntradaViabilidade {
  pacientes: number;
  pctAderentesContinuo: number;
  pctAderentesManual: number;
  mensalidadeReais: number;
  custoInternacaoReais: number;
  taxaInternacaoAnual: number;
  reducaoEsperada: number;
}

/**
 * Espelha exatamente `continuo.indicadores.viabilidade.calcular_estimativa_viabilidade`.
 * Sempre tratada como estimativa; saldos negativos permanecem negativos.
 */
export function calcularEstimativaViabilidade(
  entrada: EntradaViabilidade,
): EstimativaViabilidade {
  const {
    pacientes,
    pctAderentesContinuo,
    pctAderentesManual,
    mensalidadeReais,
    custoInternacaoReais,
    taxaInternacaoAnual,
    reducaoEsperada,
  } = entrada;

  const ganhoAderencia = (pctAderentesContinuo - pctAderentesManual) / 100.0;
  const internacoesEvitadasAno =
    pacientes * ganhoAderencia * taxaInternacaoAnual * reducaoEsperada;
  const economiaAnualReais = internacoesEvitadasAno * custoInternacaoReais;
  const custoProgramaAnualReais = pacientes * mensalidadeReais * 12.0;
  const saldoAnualReais = economiaAnualReais - custoProgramaAnualReais;

  const internacoesEquilibrioAno =
    custoInternacaoReais > 0 ? custoProgramaAnualReais / custoInternacaoReais : null;
  const internacoesEquilibrioMes =
    internacoesEquilibrioAno !== null ? internacoesEquilibrioAno / 12.0 : null;

  const denominadorReducao =
    pacientes * ganhoAderencia * taxaInternacaoAnual * custoInternacaoReais;
  const reducaoEquilibrio =
    denominadorReducao > 0 ? custoProgramaAnualReais / denominadorReducao : null;

  const mensalidadeEquilibrioReais =
    pacientes > 0 ? economiaAnualReais / (pacientes * 12.0) : null;

  return {
    ehEstimativa: true,
    ganhoAderencia,
    internacoesEvitadasAno,
    economiaAnualReais,
    custoProgramaAnualReais,
    saldoAnualReais,
    internacoesEquilibrioAno,
    internacoesEquilibrioMes,
    reducaoEquilibrio,
    mensalidadeEquilibrioReais,
  };
}
