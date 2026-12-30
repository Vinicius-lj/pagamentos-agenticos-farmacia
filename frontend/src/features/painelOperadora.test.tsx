import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../App";

afterEach(() => {
  cleanup();
});

async function abrirPainelOperadora() {
  render(<App initialPath="/" />);
  fireEvent.click(screen.getByRole("button", { name: "Operadora" }));
  fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
  await screen.findByRole("heading", { name: "Painel da operadora" });
}

describe("painel da operadora e privacidade", () => {
  it("exibe visão executiva com hero KPI >= 80%, gasto total/pac. e proteção LGPD", async () => {
    await abrirPainelOperadora();

    expect(screen.getByText("Resultado de simulação, não de pacientes reais")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "Visão executiva" }).getAttribute("aria-selected")).toBe(
      "true",
    );
    expect(
      screen.getByRole("heading", { name: /Pacientes com remédio em pelo menos 80% dos dias/i }),
    ).toBeTruthy();
    expect(screen.getByText("Gasto total por paciente (6m)")).toBeTruthy();
    expect(screen.getByText(/Por compra \(secundário\):/i)).toBeTruthy();
    expect(screen.getByText("48 pacientes")).toBeTruthy();
    expect(screen.getByText("24 pacientes")).toBeTruthy();
    expect(screen.getByText("14 pacientes")).toBeTruthy();
    expect(screen.getAllByText("Oculto para proteger a privacidade")).toHaveLength(2);
    expect(screen.queryByText(/\b4 pacientes\b/i)).toBeNull();
    expect(screen.queryByText(/\b10 pacientes\b/i)).toBeNull();
    expect(screen.queryByText(/Helena/i)).toBeNull();
    expect(screen.getByText("-R$ 44.880,00")).toBeTruthy();
  });

  it("aba Viabilidade financeira permite editar premissas e recalcula saldo", async () => {
    await abrirPainelOperadora();

    fireEvent.click(screen.getByRole("button", { name: /Simular premissas/i }));
    expect(
      screen.getByRole("tab", { name: "Viabilidade financeira" }).getAttribute("aria-selected"),
    ).toBe("true");

    const saldoBox = screen.getByTestId("saldo-anual-estimativa");
    expect(saldoBox.textContent).toContain("-R$");

    const mensalidade = screen.getByLabelText("Mensalidade (R$/mês)");
    fireEvent.change(mensalidade, { target: { value: "5" } });
    expect(saldoBox.textContent).not.toContain("-R$");
    expect(screen.getByText("Sensibilidade financeira por cenário")).toBeTruthy();
  });

  it("aba Metodologia e cenários exibe regras, limitações, estoque e nota recolhida", async () => {
    await abrirPainelOperadora();

    fireEvent.click(screen.getByRole("tab", { name: "Metodologia e cenários" }));

    expect(screen.getByText("Simulação com regra em código (não usa LLM).")).toBeTruthy();
    expect(screen.getByText(/Base anterior \(50\/30\/20/i)).toBeTruthy();
    expect(screen.getAllByText("Desfavorável ao Contínuo").length).toBeGreaterThanOrEqual(1);
    expect(
      screen.getByRole("heading", { name: "Compras e estoque sobrando ao fim dos 180 dias" }),
    ).toBeTruthy();
    expect(screen.getByText(/609,3 compras/i)).toBeTruthy();

    expect(screen.getByRole("heading", { name: "Limitações da simulação" })).toBeTruthy();
    expect(screen.getByText(/anualiza para 12 meses/i)).toBeTruthy();
    expect(screen.getByText(/crescem ao longo dos meses/i)).toBeTruthy();
    expect(screen.getByText(/efetivamente tomou o comprimido/i)).toBeTruthy();
    expect(screen.getByText(/proporções de perfil escolhidas/i)).toBeTruthy();

    const summary = screen.getByText("Como a simulação foi feita");
    const details = summary.closest("details");
    expect(details).not.toBeNull();
    expect(details?.open).toBe(false);
    fireEvent.click(summary);
    expect(details?.open).toBe(true);
    expect(screen.getByText("Alteração transparente do cenário base")).toBeTruthy();
  });

  it("bloqueia acesso da operadora à área do paciente", async () => {
    await abrirPainelOperadora();

    window.history.pushState({}, "", "/paciente");
    window.dispatchEvent(new PopStateEvent("popstate"));

    expect(
      await screen.findByRole("heading", { name: "Você não tem acesso a esta área" }),
    ).toBeTruthy();
  });
});
