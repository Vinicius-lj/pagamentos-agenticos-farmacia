import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../App";

afterEach(() => {
  cleanup();
});

describe("painel da operadora e privacidade", () => {
  it("exibe aviso de simulação e oculta grupos com menos de 10 pacientes", async () => {
    render(<App initialPath="/" />);

    fireEvent.click(screen.getByRole("button", { name: "Operadora" }));
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(await screen.findByRole("heading", { name: "Painel da operadora" })).toBeTruthy();
    expect(screen.getByText("Resultado de simulação, não de pacientes reais")).toBeTruthy();
    expect(screen.getByText("56 pacientes")).toBeTruthy();
    expect(screen.getByText("19 pacientes")).toBeTruthy();
    expect(screen.getAllByText("Oculto para proteger a privacidade")).toHaveLength(2);
    expect(screen.queryByText(/7 pacientes/i)).toBeNull();
    expect(screen.queryByText(/8 pacientes/i)).toBeNull();
    expect(screen.queryByText(/Helena/i)).toBeNull();
  });

  it("bloqueia acesso da operadora à área do paciente", async () => {
    render(<App initialPath="/" />);

    fireEvent.click(screen.getByRole("button", { name: "Operadora" }));
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
    await screen.findByRole("heading", { name: "Painel da operadora" });

    // Navega manualmente via popstate para tentar acessar /paciente
    window.history.pushState({}, "", "/paciente");
    window.dispatchEvent(new PopStateEvent("popstate"));

    expect(await screen.findByRole("heading", { name: "Você não tem acesso a esta área" })).toBeTruthy();
  });
});
