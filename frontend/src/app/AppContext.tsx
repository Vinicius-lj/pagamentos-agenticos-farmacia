import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";
import type { SessaoUsuario } from "../domain/types";
import { type AuthService, MODO_DADOS } from "../services/api";
import { entrarComCognito } from "../services/cognito";
import { criarMockStore, type MockStore } from "../services/mockBackend";

interface AppServicesContextValue {
  store: MockStore;
  modoDados: "mock" | "api";
  sessao: SessaoUsuario | null;
  entrar: (email: string, senha: string, codigoMfa: string) => Promise<SessaoUsuario>;
  sair: () => Promise<void>;
}

const AppServicesContext = createContext<AppServicesContextValue | null>(null);

export function AppServicesProvider({
  children,
  customStore,
  modoDados = MODO_DADOS,
  autenticarApi = entrarComCognito,
}: {
  children: ReactNode;
  customStore?: MockStore;
  modoDados?: "mock" | "api";
  autenticarApi?: AuthService["entrar"];
}) {
  const [store] = useState<MockStore>(() => customStore ?? criarMockStore());
  const [sessao, setSessao] = useState<SessaoUsuario | null>(null);

  const entrar = useCallback(
    async (email: string, senha: string, codigoMfa: string) => {
      const autenticar = modoDados === "api" ? autenticarApi : store.auth.entrar;
      const novaSessao = await autenticar(email, senha, codigoMfa);
      setSessao(novaSessao);
      return novaSessao;
    },
    [modoDados, autenticarApi, store],
  );

  const sair = useCallback(async () => {
    await store.auth.sair();
    setSessao(null);
  }, [store]);

  const value = useMemo(
    () => ({ store, modoDados, sessao, entrar, sair }),
    [store, modoDados, sessao, entrar, sair],
  );

  return <AppServicesContext.Provider value={value}>{children}</AppServicesContext.Provider>;
}

export function useAppServices(): AppServicesContextValue {
  const ctx = useContext(AppServicesContext);
  if (!ctx) {
    throw new Error("useAppServices deve ser usado dentro de AppServicesProvider.");
  }
  return ctx;
}
