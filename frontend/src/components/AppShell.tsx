import type { ReactNode } from "react";
import { useAppServices } from "../app/AppContext";
import { Link, useRouter } from "../app/router";
import { ClockIcon, HomeIcon, LockIcon, LogoutIcon, PillIcon } from "./Icons";

interface AppShellProps {
  modo: "publico" | "paciente" | "operadora";
  rodapeTexto?: string;
  operadoraNav?: ReactNode;
  children: ReactNode;
}

export function AppShell({
  modo,
  rodapeTexto = "Dados fictícios. Nenhuma cobrança real.",
  operadoraNav,
  children,
}: AppShellProps) {
  const { pathname, navigate } = useRouter();
  const { sair } = useAppServices();

  const handleSair = async () => {
    await sair();
    navigate("/");
  };

  const navPaciente = [
    { to: "/paciente", label: "Início", Icon: HomeIcon, ativo: pathname === "/paciente" || pathname.startsWith("/paciente/decisao") },
    { to: "/paciente/historico", label: "Histórico", Icon: ClockIcon, ativo: pathname.startsWith("/paciente/historico") || pathname.startsWith("/paciente/compras") },
    { to: "/paciente/autorizacao", label: "Autorização", Icon: LockIcon, ativo: pathname.startsWith("/paciente/autorizacao") },
  ];

  return (
    <div className="app-root">
      <header className="app-header">
        <div className="app-header-inner">
          <Link
            to={modo === "paciente" ? "/paciente" : modo === "operadora" ? "/operadora" : "/"}
            className="brand-link"
          >
            <span className="brand-mark">
              <PillIcon size={20} color="#FFFFFF" />
            </span>
            <span className="brand-name">Contínuo</span>
          </Link>

          {modo === "paciente" ? (
            <>
              <nav className="header-nav" aria-label="Menu principal">
                {navPaciente.map(({ to, label, Icon, ativo }) => (
                  <Link
                    key={to}
                    to={to}
                    className={`nav-item${ativo ? " active" : ""}`}
                    aria-current={ativo ? "page" : undefined}
                  >
                    <Icon size={19} />
                    <span>{label}</span>
                  </Link>
                ))}
              </nav>
              <button type="button" className="header-logout" onClick={handleSair}>
                <LogoutIcon size={18} />
                <span>Sair</span>
              </button>
            </>
          ) : modo === "operadora" ? (
            <>
              {operadoraNav}
              <button type="button" className="header-logout" onClick={handleSair}>
                <LogoutIcon size={18} />
                <span>Sair</span>
              </button>
            </>
          ) : (
            <span className="header-tag">Benefício do plano</span>
          )}
        </div>
      </header>

      <main className={`app-main${modo === "operadora" ? " op-main" : ""}`}>{children}</main>

      <footer className="app-footer">
        <div className="app-footer-inner">
          <span className="footer-eyebrow">
            {modo === "operadora" ? "CONTÍNUO / SIMULAÇÃO" : "CONTÍNUO / DEMONSTRAÇÃO"}
          </span>
          <span className="footer-copy">
            {modo === "operadora"
              ? "Resultado de simulação, não de pacientes reais · Regra em código (sem LLM) · Valores financeiros são estimativas."
              : rodapeTexto}
          </span>
        </div>
      </footer>
    </div>
  );
}
