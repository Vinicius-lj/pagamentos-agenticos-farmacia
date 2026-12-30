import type { RegiaoBruta, RegiaoProtegida } from "./types";

/** Regra LGPD do Contínuo: grupos com menos de 10 pacientes nunca exibem métricas. */
export const MINIMO_PACIENTES_VISIVEL = 10;

export function aplicarPrivacidadeRegioes(regioes: RegiaoBruta[]): RegiaoProtegida[] {
  return regioes.map((item) => {
    if (item.pacientes < MINIMO_PACIENTES_VISIVEL) {
      return {
        regiao: item.regiao,
        oculta: true,
        pacientes: null,
        diasSemRemedioMes: null,
      };
    }
    return {
      regiao: item.regiao,
      oculta: false,
      pacientes: item.pacientes,
      diasSemRemedioMes: item.diasSemRemedioMes,
    };
  });
}
