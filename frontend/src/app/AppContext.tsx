import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useMemo,
  useRef,
  useState,
} from "react";
import type { SessaoUsuario } from "../domain/types";
import { type AuthService, MODO_DADOS } from "../services/api";
import { criarApiStore } from "../services/apiBackend";
import { entrarComCognito } from "../services/cognito";
import { criarMockStore, type MockStore } from "../services/mockBackend";

interface AppServicesContextValue {
  store: MockStore;
  modoDados: "mock" | "api";
  sessao: SessaoUsuario | null;
  entrar: (email: string, senha: string, codigoMfa: string) => Promise<SessaoUsuario>;
  confirmarIdentidade: (senha: string, codigoMfa: string) => Promise<SessaoUsuario>;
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
  const sessaoRef = useRef<SessaoUsuario | null>(null);
  const [sessao, setSessao] = useState<SessaoUsuario | null>(null);
  const [store] = useState<MockStore>(() => {
    if (customStore) return customStore;
    if (modoDados === "api") {
      return criarApiStore({ obterSessao: () => sessaoRef.current });
    }
    return criarMockStore();
  });

  const entrar = useCallback(
    async (email: string, senha: string, codigoMfa: string) => {
      const autenticar = modoDados === "api" ? autenticarApi : store.auth.entrar;
      const novaSessao = await autenticar(email, senha, codigoMfa);
      sessaoRef.current = novaSessao;
      setSessao(novaSessao);
      return novaSessao;
    },
    [modoDados, autenticarApi, store],
  );

  const confirmarIdentidade = useCallback(
    async (senha: string, codigoMfa: string) => {
      const atual = sessaoRef.current;
      if (!atual) {
        throw new Error("Sua sessão expirou. Entre novamente.");
      }
      const autenticar = modoDados === "api" ? autenticarApi : store.auth.entrar;
      const novaSessao = await autenticar(atual.email, senha, codigoMfa);
      sessaoRef.current = novaSessao;
      setSessao(novaSessao);
      return novaSessao;
    },
    [modoDados, autenticarApi, store],
  );

  const sair = useCallback(async () => {
    await store.auth.sair();
    sessaoRef.current = null;
    setSessao(null);
  }, [store]);

  const value = useMemo(
    () => ({ store, modoDados, sessao, entrar, confirmarIdentidade, sair }),
    [store, modoDados, sessao, entrar, confirmarIdentidade, sair],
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
