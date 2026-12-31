import { useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { Link } from "../../app/router";
import { AppShell } from "../../components/AppShell";
import { StatusBadge } from "../../components/StatusBadge";
import { formatarMoeda, formatarMoedaCompacta } from "../../domain/formatters";
import type { MandatoAtivo } from "../../domain/types";

export function AutorizacaoPage() {
  const { store } = useAppServices();
  const [mandato, setMandato] = useState<MandatoAtivo | null | undefined>(undefined);
  const [erro, setErro] = useState<string | null>(null);
  const [confirmandoDesligamento, setConfirmandoDesligamento] = useState(false);
  const [desligando, setDesligando] = useState(false);

  useEffect(() => {
    setErro(null);
    void store.paciente
      .obterResumo()
      .then((r) => setMandato(r.mandato))
      .catch((e) => {
        setErro(e instanceof Error && e.message ? e.message : "Não foi possível carregar sua autorização.");
        setMandato(null);
      });
  }, [store]);

  const handleConfirmarDesligar = async () => {
    setErro(null);
    setDesligando(true);
    try {
      const atualizado = await store.paciente.desligarAutorizacao();
      setMandato(atualizado.mandato);
      setConfirmandoDesligamento(false);
    } catch (e) {
      setErro(e instanceof Error && e.message ? e.message : "Não foi possível desligar a reposição.");
    } finally {
      setDesligando(false);
    }
  };

  if (mandato === undefined) {
    return (
      <AppShell modo="paciente">
        <p className="body-text">Carregando…</p>
      </AppShell>
    );
  }

  if (!mandato) {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">REPOSIÇÃO AUTOMÁTICA</p>
          <h1 className="page-title">Sua autorização</h1>
          <p className="page-subtitle">Você ainda não tem uma autorização ativa.</p>
        </div>
        {erro && (
          <div className="alert-box alert-error" role="alert">
            <span>{erro}</span>
          </div>
        )}
        <section className="card">
          <StatusBadge rotulo="Sem autorização" tom="info" icone="clock" />
          <p className="body-text">
            Defina o medicamento, as farmácias e os limites de gasto para ativar a reposição.
          </p>
          <Link to="/paciente/autorizacao/nova" className="btn btn-primary" style={{ width: "fit-content" }}>
            Criar autorização
          </Link>
        </section>
      </AppShell>
    );
  }

  if (confirmandoDesligamento) {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">CONFIRMAR DESLIGAMENTO</p>
          <h1 className="page-title">Desligar reposição automática?</h1>
        </div>
        <section className="card">
          <StatusBadge rotulo="Essa ação interrompe a reposição" tom="warning" icone="warn" />
          <p className="body-text">
            O Contínuo não fará novas compras automáticas. As que já foram feitas não serão
            canceladas e continuarão no histórico.
          </p>
          {erro && (
            <div className="alert-box alert-error" role="alert">
              <span>{erro}</span>
            </div>
          )}
          <div className="btn-row">
            <button
              type="button"
              className="btn btn-danger-outline"
              disabled={desligando}
              onClick={() => void handleConfirmarDesligar()}
            >
              {desligando ? "Desligando…" : "Sim, desligar"}
            </button>
            <button
              type="button"
              className="btn btn-primary"
              disabled={desligando}
              onClick={() => {
                setConfirmandoDesligamento(false);
                setErro(null);
              }}
            >
              Manter reposição
            </button>
          </div>
        </section>
      </AppShell>
    );
  }

  const desligada = mandato.situacao === "REVOGADO";
  const esgotada = mandato.situacao === "ESGOTADO";
  const percentualGasto =
    mandato.maxTotalCentavos > 0
      ? Math.min(100, Math.round((mandato.totalGastoCentavos / mandato.maxTotalCentavos) * 100))
      : 0;

  return (
    <AppShell modo="paciente">
      <div className="page-header">
        <p className="eyebrow">REPOSIÇÃO AUTOMÁTICA</p>
        <h1 className="page-title">Sua autorização</h1>
        <p className="page-subtitle">
          {desligada
            ? "O Contínuo não fará novas compras automáticas."
            : "Acompanhe suas regras e quanto você já usou."}
        </p>
      </div>

      {erro && (
        <div className="alert-box alert-error" role="alert">
          <span>{erro}</span>
        </div>
      )}

      <div className="two-col">
        <section className="card">
          {desligada ? (
            <StatusBadge rotulo="Reposição desligada" tom="danger" icone="x" />
          ) : esgotada ? (
            <StatusBadge rotulo="Autorização esgotada" tom="warning" icone="warn" />
          ) : (
            <StatusBadge rotulo="Reposição ativa" tom="success" icone="check" />
          )}

          <h2 className="card-title">Regras da autorização</h2>

          <div className="kv-list">
            <div className="kv-stack">
              <span className="kv-key">Medicamento</span>
              <span className="kv-val">{mandato.produtoTitulo}</span>
            </div>
            <div className="kv-stack">
              <span className="kv-key">Genérico</span>
              <span className="kv-val">
                {mandato.aceitaGenerico ? "Sim, aceito genérico" : "Somente referência"}
              </span>
            </div>
            <div className="kv-stack">
              <span className="kv-key">Farmácias autorizadas</span>
              <span className="kv-val">
                {mandato.farmacias.map((f) => f.nome).join(" e ")}
              </span>
            </div>
            <div className="kv-stack">
              <span className="kv-key">Uso e estoque inicial</span>
              <span className="kv-val">
                {mandato.consumoDiario} comprimido por dia · {mandato.estoqueInicial} em casa
              </span>
            </div>
            <div className="kv-stack">
              <span className="kv-key">Limite por compra</span>
              <span className="kv-val">
                {formatarMoeda(mandato.maxPorCompraCentavos)}, com frete
              </span>
            </div>
            <div className="kv-stack">
              <span className="kv-key">Limite total</span>
              <span className="kv-val">{formatarMoeda(mandato.maxTotalCentavos)}</span>
            </div>
            <div className="kv-stack">
              <span className="kv-key">Máximo de compras</span>
              <span className="kv-val">{mandato.maxCompras} compras</span>
            </div>
            <div className="kv-stack">
              <span className="kv-key">Intervalo mínimo</span>
              <span className="kv-val">{mandato.intervaloMinimoDias} dias entre compras</span>
            </div>
            <div className="kv-stack">
              <span className="kv-key">Validade</span>
              <span className="kv-val">Até {mandato.validoAteTexto}</span>
            </div>
            <div className="kv-stack">
              <span className="kv-key">Preferência de entrega</span>
              <span className="kv-val">{mandato.preferencia}</span>
            </div>
          </div>
        </section>

        <div className="stack-md">
          <section className="card">
            <h2 className="card-title">Uso dos limites</h2>
            <span
              style={{
                fontSize: "34px",
                fontWeight: 700,
                color: "var(--color-text)",
                lineHeight: 1.15,
              }}
            >
              {formatarMoedaCompacta(mandato.totalGastoCentavos)} de{" "}
              {formatarMoedaCompacta(mandato.maxTotalCentavos)}
            </span>
            <div
              className="progress-track"
              role="progressbar"
              aria-valuenow={percentualGasto}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-label="Percentual do limite total utilizado"
            >
              <div
                className="progress-fill"
                style={{ width: `${percentualGasto}%` }}
              />
            </div>
            <span className="kv-val-strong">
              {mandato.quantidadeCompras} de {mandato.maxCompras} compras
            </span>
          </section>

          <section className="card">
            <h2 className="card-title">Você tem o controle</h2>
            {desligada || esgotada ? (
              <>
                <p className="body-text">
                  Para retomar a reposição automática, crie uma nova autorização com as regras que
                  preferir.
                </p>
                <Link to="/paciente/autorizacao/nova" className="btn btn-primary btn-full">
                  Criar nova autorização
                </Link>
              </>
            ) : (
              <>
                <p className="body-text">
                  Desligar impede novas compras automáticas. Compras já feitas seguem no histórico.
                </p>
                <button
                  type="button"
                  className="btn btn-danger-outline btn-full"
                  onClick={() => setConfirmandoDesligamento(true)}
                >
                  Desligar reposição automática
                </button>
              </>
            )}
          </section>
        </div>
      </div>
    </AppShell>
  );
}
