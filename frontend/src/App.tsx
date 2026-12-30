import { AppServicesProvider, useAppServices } from "./app/AppContext";
import { Link, RouterProvider, useRouter } from "./app/router";
import { AppShell } from "./components/AppShell";
import { EntrarPage } from "./features/auth/EntrarPage";
import { PainelOperadoraPage } from "./features/operadora/PainelOperadoraPage";
import { AprovarCompraPage } from "./features/paciente/AprovarCompraPage";
import { AutorizacaoPage } from "./features/paciente/AutorizacaoPage";
import { ComprovantePage } from "./features/paciente/ComprovantePage";
import { HistoricoPage } from "./features/paciente/HistoricoPage";
import { InicioPage } from "./features/paciente/InicioPage";
import { NovaAutorizacaoPage } from "./features/paciente/NovaAutorizacaoPage";
import type { AuthService } from "./services/api";
import type { MockStore } from "./services/mockBackend";

function AcessoNegado({ destino }: { destino: string }) {
  return (
    <AppShell modo="publico">
      <div className="page-header">
        <p className="eyebrow">ACESSO RESTRITO</p>
        <h1 className="page-title">Você não tem acesso a esta área</h1>
        <p className="page-subtitle">
          Cada perfil acessa somente o próprio ambiente para proteger a privacidade.
        </p>
      </div>
      <Link to={destino} className="btn btn-primary" style={{ width: "fit-content" }}>
        Voltar ao meu painel
      </Link>
    </AppShell>
  );
}

function Rotas() {
  const { pathname } = useRouter();
  const { sessao } = useAppServices();

  if (pathname === "/" || pathname === "/entrar") {
    return <EntrarPage />;
  }

  if (!sessao) {
    return <EntrarPage />;
  }

  if (pathname.startsWith("/operadora")) {
    if (sessao.perfil !== "operadora") {
      return <AcessoNegado destino="/paciente" />;
    }
    return <PainelOperadoraPage />;
  }

  if (pathname.startsWith("/paciente")) {
    if (sessao.perfil !== "paciente") {
      return <AcessoNegado destino="/operadora" />;
    }
    if (pathname === "/paciente") return <InicioPage />;
    if (pathname === "/paciente/decisao") return <AprovarCompraPage />;
    if (pathname === "/paciente/historico") return <HistoricoPage />;
    if (pathname === "/paciente/autorizacao") return <AutorizacaoPage />;
    if (pathname === "/paciente/autorizacao/nova") return <NovaAutorizacaoPage />;
    if (pathname.startsWith("/paciente/compras/")) {
      const compraId = decodeURIComponent(pathname.slice("/paciente/compras/".length));
      return <ComprovantePage compraId={compraId} />;
    }
    return <InicioPage />;
  }

  return sessao.perfil === "operadora" ? <PainelOperadoraPage /> : <InicioPage />;
}

export function App({
  initialPath,
  customStore,
  modoDados,
  autenticarApi,
}: {
  initialPath?: string;
  customStore?: MockStore;
  modoDados?: "mock" | "api";
  autenticarApi?: AuthService["entrar"];
} = {}) {
  return (
    <AppServicesProvider
      customStore={customStore}
      modoDados={modoDados}
      autenticarApi={autenticarApi}
    >
      <RouterProvider initialPath={initialPath}>
        <Rotas />
      </RouterProvider>
    </AppServicesProvider>
  );
}
