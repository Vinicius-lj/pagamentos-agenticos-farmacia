import { render, screen } from "@testing-library/react";
import { expect, test } from "vitest";
import { App } from "./App";

test("mostra o nome do projeto e a tela de entrada", () => {
  render(<App initialPath="/" />);

  expect(screen.getByText("Contínuo")).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Entrar" })).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Seu remédio em dia." })).toBeTruthy();
});
