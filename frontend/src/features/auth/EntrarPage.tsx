import { type FormEvent, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { useRouter } from "../../app/router";
import { AppShell } from "../../components/AppShell";
import { CartelaComprimidos } from "../../components/CartelaComprimidos";
import { ArrowRightIcon } from "../../components/Icons";
import { ErroCodigoMfa } from "../../services/api";

export function EntrarPage() {
  const { entrar } = useAppServices();
  const { navigate } = useRouter();

  const [email, setEmail] = useState("paciente@demo.com");
  const [senha, setSenha] = useState("••••••••");
  const [codigo, setCodigo] = useState("123456");
  const [erroCodigo, setErroCodigo] = useState(false);
  const [carregando, setCarregando] = useState(false);

  const executarLogin = async (codigoParaUsar: string) => {
    setErroCodigo(false);
    setCarregando(true);
    try {
      const sessao = await entrar(email, senha, codigoParaUsar);
      navigate(sessao.perfil === "operadora" ? "/operadora" : "/paciente", true);
    } catch (erro) {
      if (erro instanceof ErroCodigoMfa) {
        setCodigo(codigoParaUsar);
        setErroCodigo(true);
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
    setErroCodigo(false);
  };

  if (carregando) {
    return (
      <AppShell modo="publico">
        <div className="page-header">
          <p className="eyebrow">ACESSO DE DEMONSTRAÇÃO</p>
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
          <p className="body-text">Escolha uma conta de teste. Não há autocadastro.</p>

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

          <form className="stack-sm" onSubmit={handleSubmit} style={{ gap: "16px" }}>
            <div className="field">
              <label className="field-label" htmlFor="login-email">
                E-mail
              </label>
              <input
                id="login-email"
                type="email"
                className="field-input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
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
                className="field-input"
                value={senha}
                onChange={(e) => setSenha(e.target.value)}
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
                maxLength={6}
                className="field-input"
                value={codigo}
                onChange={(e) => {
                  setCodigo(e.target.value);
                  setErroCodigo(false);
                }}
                required
              />
            </div>

            {erroCodigo && (
              <div className="alert-box alert-error" role="alert">
                <strong>Código incorreto</strong>
                <span>Use o código de teste 123456 e tente novamente.</span>
              </div>
            )}

            <button type="submit" className="btn btn-primary btn-full">
              <ArrowRightIcon size={17} />
              <span>Entrar</span>
            </button>

            {erroCodigo ? (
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
            )}
          </form>
        </section>
      </div>
    </AppShell>
  );
}
