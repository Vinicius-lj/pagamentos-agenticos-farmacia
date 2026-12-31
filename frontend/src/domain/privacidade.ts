import type { RegiaoProtegida } from "./types";

export const TEXTO_GRUPO_OCULTO = "Oculto para proteger a privacidade";

export type ExibicaoRegiao =
  | { regiao: string; oculta: true; mensagem: string }
  | {
      regiao: string;
      oculta: false;
      pacientes: number;
      pctAderentesManual: number;
      pctAderentesContinuo: number;
      diasSemRemedioManualMes: number;
      diasSemRemedioContinuoMes: number;
    };

/**
 * Apenas formata o resultado que já chega suprimido do backend.
 * Nenhuma regra de ocultação ou limiar de pacientes roda no navegador.
 */
export function descreverRegiao(item: RegiaoProtegida): ExibicaoRegiao {
  if (
    item.oculta ||
    item.pacientes === null ||
    item.pctAderentesManual === null ||
    item.pctAderentesContinuo === null ||
    item.diasSemRemedioManualMes === null ||
    item.diasSemRemedioContinuoMes === null
  ) {
    return {
      regiao: item.regiao,
      oculta: true,
      mensagem: TEXTO_GRUPO_OCULTO,
    };
  }
  return {
    regiao: item.regiao,
    oculta: false,
    pacientes: item.pacientes,
    pctAderentesManual: item.pctAderentesManual,
    pctAderentesContinuo: item.pctAderentesContinuo,
    diasSemRemedioManualMes: item.diasSemRemedioManualMes,
    diasSemRemedioContinuoMes: item.diasSemRemedioContinuoMes,
  };
}
