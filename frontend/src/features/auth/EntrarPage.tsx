import { type FormEvent, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { useRouter } from "../../app/router";
import { AppShell } from "../../components/AppShell";
import { CartelaComprimidos } from "../../components/CartelaComprimidos";
import { ArrowRightIcon } from "../../components/Icons";
import { ErroCodigoMfa, ErroCredenciais } from "../../services/api";

interface ErroAuth {
  tipo: "credenciais" | "mfa" | "geral";
  titulo: string;
  detalhe: string;
}

export function EntrarPage() {
  const { entrar, modoDados } = useAppServices();
  const { navigate } = useRouter();
  const modoDemo = modoDados === "mock";

  const [email, setEmail] = useState(modoDemo ? "paciente@demo.com" : "");
  const [senha, setSenha] = useState(modoDemo ? "••••••••" : "");
  const [codigo, setCodigo] = useState(modoDemo ? "123456" : "");
  const [erroAuth, setErroAuth] = useState<ErroAuth | null>(null);
  const [carregando, setCarregando] = useState(false);

  const executarLogin = async (codigoParaUsar: string) => {
    setErroAuth(null);
    setCarregando(true);
    try {
      const sessao = await entrar(email, senha, codigoParaUsar);
      navigate(sessao.perfil === "operadora" ? "/operadora" : "/paciente", true);
    } catch (erro) {
      if (erro instanceof ErroCredenciais) {
        setErroAuth({
          tipo: "credenciais",
          titulo: "E-mail ou senha incorretos",
          detalhe: "Confira seus dados e tente novamente.",
        });
      } else if (erro instanceof ErroCodigoMfa) {
        setCodigo(codigoParaUsar);
        setErroAuth({
          tipo: "mfa",
          titulo: "Código incorreto",
          detalhe:
            erro.message ||
            (modoDemo
              ? "Use o código de teste 123456 e tente novamente."
              : "Confira o aplicativo autenticador e tente novamente."),
        });
      } else {
        setErroAuth({
          tipo: "geral",
          titulo: "Não foi possível entrar",
          detalhe:
            erro instanceof Error && erro.message
              ? erro.message
              : "Tente novamente em instantes.",
        });
      }
    } finally {
      setCarregando(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void executarLogin(codigo);
  };

  const selecionarConta = (tipo: "paciente" | "operadora") => {
    setEmail(tipo === "paciente" ? "paciente@demo.com" : "operadora@demo.com");
    setErroAuth(null);
  };

  if (carregando) {
    return (
      <AppShell modo="publico">
        <div className="page-header">
          <p className="eyebrow">{modoDemo ? "ACESSO DE DEMONSTRAÇÃO" : "ACESSO SEGURO"}</p>
          <h1 className="page-title">Carregando</h1>
          <p className="page-subtitle">Preparando seu acesso…</p>
        </div>
        <div className="card">
          <p className="body-text">Aguarde um instante.</p>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell modo="publico">
      <div className="two-col">
        <section className="card card-hero-dark" aria-label="Sobre o Contínuo">
          <p
            className="eyebrow"
            style={{ color: "#CCFBF1" }}
          >
            BENEFÍCIO / REPOSIÇÃO AUTOMÁTICA
          </p>
          <h1
            style={{
              fontSize: "58px",
              fontWeight: 700,
              lineHeight: 1.08,
              color: "#FFFFFF",
              margin: 0,
            }}
          >
            Seu remédio em dia.
          </h1>
          <p
            style={{
              fontSize: "18px",
              color: "#E1E5FF",
              lineHeight: 1.35,
              margin: 0,
            }}
          >
            Autorize uma vez. O Contínuo acompanha seu estoque e repõe antes de acabar,
            respeitando os limites que você definiu.
          </p>
          <CartelaComprimidos ativos={21} total={30} variante="hero" />
          <p
            style={{
              fontSize: "18px",
              color: "#E1E5FF",
              lineHeight: 1.35,
              margin: 0,
            }}
          >
            Você acompanha cada compra e pode desligar quando quiser.
          </p>
        </section>

        <section className="card" aria-labelledby="entrar-titulo" style={{ padding: "34px" }}>
          <h2
            id="entrar-titulo"
            style={{
              fontSize: "40px",
              fontWeight: 700,
              lineHeight: 1.08,
              color: "var(--color-text)",
              margin: 0,
            }}
          >
            Entrar
          </h2>
          <p className="body-text">
            {modoDemo
              ? "Escolha uma conta de teste. Não há autocadastro."
              : "Use o e-mail e a senha do seu plano e o código do aplicativo autenticador. Não há autocadastro."}
          </p>

          {modoDemo && (
            <div className="btn-row">
              <button
                type="button"
                className={`btn btn-soft${email.includes("paciente") ? " selected" : ""}`}
                style={{ flex: 1 }}
                onClick={() => selecionarConta("paciente")}
              >
                Paciente
              </button>
              <button
                type="button"
                className={`btn btn-soft${email.includes("operadora") ? " selected" : ""}`}
                style={{ flex: 1 }}
                onClick={() => selecionarConta("operadora")}
              >
                Operadora
              </button>
            </div>
          )}

          <form className="stack-sm" onSubmit={handleSubmit} style={{ gap: "16px" }}>
            <div className="field">
              <label className="field-label" htmlFor="login-email">
                E-mail
              </label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                placeholder={modoDemo ? undefined : "voce@exemplo.com"}
                className="field-input"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  setErroAuth(null);
                }}
                required
              />
            </div>

            <div className="field">
              <label className="field-label" htmlFor="login-senha">
                Senha
              </label>
              <input
                id="login-senha"
                type="password"
                autoComplete="current-password"
                placeholder={modoDemo ? undefined : "Digite sua senha"}
                className="field-input"
                value={senha}
                onChange={(e) => {
                  setSenha(e.target.value);
                  setErroAuth(null);
                }}
                required
              />
            </div>

            <div className="field">
              <label className="field-label" htmlFor="login-codigo">
                Código de 6 números
              </label>
              <input
                id="login-codigo"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                maxLength={6}
                placeholder={modoDemo ? undefined : "000000"}
                className="field-input"
                value={codigo}
                onChange={(e) => {
                  setCodigo(e.target.value);
                  setErroAuth(null);
                }}
                required
              />
            </div>

            {erroAuth && (
              <div className="alert-box alert-error" role="alert">
                <strong>{erroAuth.titulo}</strong>
                <span>{erroAuth.detalhe}</span>
              </div>
            )}

            <button type="submit" className="btn btn-primary btn-full">
              <ArrowRightIcon size={17} />
              <span>Entrar</span>
            </button>

            {modoDemo &&
              (erroAuth?.tipo === "mfa" ? (
                <button
                  type="button"
                  className="btn btn-secondary btn-full"
                  onClick={() => {
                    setCodigo("123456");
                    void executarLogin("123456");
                  }}
                >
                  Usar 123456 e entrar
                </button>
              ) : (
                <button
                  type="button"
                  className="btn btn-secondary btn-full"
                  onClick={() => void executarLogin("000000")}
                >
                  Testar código 000000
                </button>
              ))}
          </form>
        </section>
      </div>
    </AppShell>
  );
}
