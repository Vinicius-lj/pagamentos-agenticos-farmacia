import { describe, expect, it } from "vitest";
import indicadoresSimulados from "../services/indicadoresSimulados.json";
import { descreverRegiao, TEXTO_GRUPO_OCULTO } from "./privacidade";

describe("exibição de regiões protegidas pelo backend", () => {
  it("exibe região visível com métricas fornecidas pelo backend", () => {
    const exibicao = descreverRegiao({
      regiao: "Sudeste",
      oculta: false,
      pacientes: 48,
      pctAderentesManual: 70.62,
      pctAderentesContinuo: 97.43,
      diasSemRemedioManualMes: 3.85,
      diasSemRemedioContinuoMes: 0.54,
    });

    expect(exibicao).toEqual({
      regiao: "Sudeste",
      oculta: false,
      pacientes: 48,
      pctAderentesManual: 70.62,
      pctAderentesContinuo: 97.43,
      diasSemRemedioManualMes: 3.85,
      diasSemRemedioContinuoMes: 0.54,
    });
  });

  it("exibe aviso de privacidade quando o backend marca o grupo como oculto", () => {
    const exibicao = descreverRegiao({
      regiao: "Norte",
      oculta: true,
      pacientes: null,
      pctAderentesManual: null,
      pctAderentesContinuo: null,
      diasSemRemedioManualMes: null,
      diasSemRemedioContinuoMes: null,
    });

    expect(exibicao).toEqual({
      regiao: "Norte",
      oculta: true,
      mensagem: TEXTO_GRUPO_OCULTO,
    });
  });

  it("não aplica regra própria de ocultação no navegador quando oculta=false", () => {
    const exibicao = descreverRegiao({
      regiao: "Teste",
      oculta: false,
      pacientes: 5,
      pctAderentesManual: 40,
      pctAderentesContinuo: 90,
      diasSemRemedioManualMes: 3,
      diasSemRemedioContinuoMes: 0.2,
    });

    expect(exibicao.oculta).toBe(false);
  });

  it("garante que indicadoresSimulados.json não contém contagens nem métricas de grupos ocultos", () => {
    const texto = JSON.stringify(indicadoresSimulados);
    expect(texto).not.toContain('"regioesBase"');
    expect(texto).not.toContain('"regioesBrutas"');

    const ocultas = indicadoresSimulados.regioes.filter((r) => r.oculta);
    expect(ocultas.length).toBeGreaterThanOrEqual(2);
    for (const r of ocultas) {
      expect(r.pacientes).toBeNull();
      expect(r.pctAderentesManual).toBeNull();
      expect(r.pctAderentesContinuo).toBeNull();
      expect(r.diasSemRemedioManualMes).toBeNull();
      expect(r.diasSemRemedioContinuoMes).toBeNull();
    }
  });
});
