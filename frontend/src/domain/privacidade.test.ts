import { describe, expect, it } from "vitest";
import { aplicarPrivacidadeRegioes, MINIMO_PACIENTES_VISIVEL } from "./privacidade";

describe("privacidade dos grupos da operadora", () => {
  it("mantém o limiar mínimo em 10 pacientes", () => {
    expect(MINIMO_PACIENTES_VISIVEL).toBe(10);
  });

  it("oculta regiões com menos de 10 pacientes e não expõe métricas", () => {
    const resultado = aplicarPrivacidadeRegioes([
      { regiao: "Sudeste", pacientes: 56, diasSemRemedioMes: 1.12 },
      { regiao: "Centro-Oeste", pacientes: 10, diasSemRemedioMes: 0.75 },
      { regiao: "Norte", pacientes: 9, diasSemRemedioMes: 1.45 },
      { regiao: "Sul", pacientes: 3, diasSemRemedioMes: 0.9 },
    ]);

    expect(resultado[0]).toEqual({
      regiao: "Sudeste",
      oculta: false,
      pacientes: 56,
      diasSemRemedioMes: 1.12,
    });
    expect(resultado[1].oculta).toBe(false);
    expect(resultado[1].pacientes).toBe(10);

    expect(resultado[2]).toEqual({
      regiao: "Norte",
      oculta: true,
      pacientes: null,
      diasSemRemedioMes: null,
    });
    expect(resultado[3]).toEqual({
      regiao: "Sul",
      oculta: true,
      pacientes: null,
      diasSemRemedioMes: null,
    });
  });
});
