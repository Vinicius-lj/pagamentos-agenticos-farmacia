import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { App } from "../App";
import { criarMockStore } from "../services/mockBackend";

afterEach(() => {
  cleanup();
});

async function entrarComoPaciente() {
  render(<App initialPath="/" />);
  fireEvent.click(screen.getByRole("button", { name: "Entrar" }));
  await screen.findByRole("heading", { name: "Olá, Helena" });
}

describe("fluxo do paciente", () => {
  it("exibe erro para código 000000 e entra com 123456", async () => {
    render(<App initialPath="/" />);
    fireEvent.click(screen.getByRole("button", { name: "Testar código 000000" }));

    expect(await screen.findByText("Código incorreto")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Usar 123456 e entrar" }));
    expect(await screen.findByRole("heading", { name: "Olá, Helena" })).toBeTruthy();
  });

  it("permite enviar recado sem alterar limites", async () => {
    await entrarComoPaciente();

    const input = screen.getByLabelText("Deixar um recado");
    fireEvent.change(input, { target: { value: "Prefiro entrega à tarde" } });
    fireEvent.click(screen.getByRole("button", { name: "Enviar recado" }));

    expect(await screen.findByText("Recado enviado para a próxima verificação.")).toBeTruthy();
  });

  it("aprova compra acima do limite com código e exibe comprovante a caminho", async () => {
    await entrarComoPaciente();

    fireEvent.click(screen.getByRole("link", { name: "Revisar compra" }));
    expect(await screen.findByRole("heading", { name: "Aprovar compra" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: /Aprovar e pagar/ }));
    expect(await screen.findByRole("heading", { name: "Confirmar compra" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Confirmar pagamento" }));
    expect(await screen.findByRole("heading", { name: "Comprovante" })).toBeTruthy();
    expect(screen.getByText("Paga e a caminho")).toBeTruthy();
  });

  it("exibe pagamento em confirmação sem botão de pagar novamente", async () => {
    await entrarComoPaciente();

    fireEvent.click(screen.getByRole("link", { name: "Histórico" }));
    expect(await screen.findByRole("heading", { name: "Histórico" })).toBeTruthy();

    fireEvent.click(screen.getByText("Estamos confirmando o pagamento"));
    expect(await screen.findByText("Aguarde a confirmação. Não é preciso pagar de novo.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /pagar/i })).toBeNull();
  });

  it("trata pendência NOVO_MANDATO mostrando motivo, sem opção de aprovar", async () => {
    const store = criarMockStore();
    const obterResumoOriginal = store.paciente.obterResumo;
    store.paciente.obterResumo = async () => {
      const resumo = await obterResumoOriginal();
      return {
        ...resumo,
        mandato: resumo.mandato ? { ...resumo.mandato, situacao: "ATIVO" } : null,
        pendencia: {
          excecaoId: "m1#2027-06#NOVO_MANDATO",
          tipo: "NOVO_MANDATO",
          situacao: "PENDENTE",
          mandateId: "m1",
          ciclo: "2027-06",
          farmacia: "",
          titulo: "Medicamento de demonstração",
          quantidade: 30,
          valorCentavos: 0,
          limitePorCompraCentavos: 4500,
          prazoEntregaDias: 0,
          motivo: "O saldo da sua autorização não cobre uma nova compra.",
        },
      };
    };

    render(<App initialPath="/" customStore={store} />);
    fireEvent.click(screen.getByRole("button", { name: "Entrar" }));

    expect(
      await screen.findByText("O saldo da sua autorização não cobre uma nova compra."),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "Criar nova autorização" })).toBeTruthy();
    expect(screen.queryByRole("link", { name: "Revisar compra" })).toBeNull();
    expect(screen.queryByRole("button", { name: /aprovar|pagar/i })).toBeNull();

    window.history.pushState({}, "", "/paciente/decisao");
    window.dispatchEvent(new PopStateEvent("popstate"));

    expect(
      await screen.findByText("O saldo da sua autorização não cobre uma nova compra."),
    ).toBeTruthy();
    expect(screen.getByRole("link", { name: "Criar nova autorização" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /aprovar|pagar/i })).toBeNull();
  });
});
