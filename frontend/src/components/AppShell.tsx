import type { ReactNode } from "react";
import { useAppServices } from "../app/AppContext";
import { Link, useRouter } from "../app/router";
import { ClockIcon, HomeIcon, InfoIcon, LockIcon, LogoutIcon, PillIcon } from "./Icons";

interface AppShellProps {
  modo: "publico" | "paciente" | "operadora";
  rodapeTexto?: string;
  children: ReactNode;
}

export function AppShell({
  modo,
  rodapeTexto = "Dados fictícios. Nenhuma cobrança real.",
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
        {modo === "operadora" ? (
          <div className="app-header-inner operadora-stack">
            <div className="operadora-top-row">
              <Link to="/operadora" className="brand-link">
                <span className="brand-mark">
                  <PillIcon size={20} color="#FFFFFF" />
                </span>
                <span className="brand-name">Contínuo</span>
              </Link>
              <button type="button" className="header-logout" onClick={handleSair}>
                <LogoutIcon size={18} />
                <span>Sair</span>
              </button>
            </div>
            <div className="sim-banner" role="note">
              <InfoIcon size={17} />
              <span>Resultado de simulação, não de pacientes reais</span>
            </div>
          </div>
        ) : (
          <div className="app-header-inner">
            <Link to={modo === "paciente" ? "/paciente" : "/"} className="brand-link">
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
            ) : (
              <span className="header-tag">Benefício do plano</span>
            )}
          </div>
        )}
      </header>

      <main className="app-main">{children}</main>

      <footer className="app-footer">
        <div className="app-footer-inner">
          <span className="footer-eyebrow">CONTÍNUO / DEMONSTRAÇÃO</span>
          <span className="footer-copy">{rodapeTexto}</span>
        </div>
      </footer>
    </div>
  );
}
