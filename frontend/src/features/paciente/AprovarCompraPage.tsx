import { type FormEvent, useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { Link, useRouter } from "../../app/router";
import { AppShell } from "../../components/AppShell";
import { StatusBadge } from "../../components/StatusBadge";
import { formatarMoeda } from "../../domain/formatters";
import type { ExcecaoPendente } from "../../domain/types";
import { ErroCodigoMfa } from "../../services/api";

export function AprovarCompraPage() {
  const { store } = useAppServices();
  const { navigate } = useRouter();

  const [pendencia, setPendencia] = useState<ExcecaoPendente | null>(null);
  const [carregado, setCarregado] = useState(false);
  const [etapa, setEtapa] = useState<"revisar" | "confirmar" | "recusada">("revisar");
  const [codigo, setCodigo] = useState("123456");
  const [erroCodigo, setErroCodigo] = useState(false);

  useEffect(() => {
    void store.paciente.obterResumo().then((r) => {
      setPendencia(r.pendencia);
      setCarregado(true);
    });
  }, [store]);

  const confirmarCompra = async (codigoParaUsar: string) => {
    if (!pendencia) return;
    setErroCodigo(false);
    try {
      const compra = await store.paciente.aprovarPendencia(pendencia.excecaoId, codigoParaUsar);
      navigate(`/paciente/compras/${compra.id}`);
    } catch (erro) {
      if (erro instanceof ErroCodigoMfa) {
        setCodigo(codigoParaUsar);
        setErroCodigo(true);
      }
    }
  };

  const handleRecusar = async () => {
    if (!pendencia) return;
    await store.paciente.recusarPendencia(pendencia.excecaoId);
    setEtapa("recusada");
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void confirmarCompra(codigo);
  };

  if (!carregado) {
    return (
      <AppShell modo="paciente">
        <p className="body-text">Carregando…</p>
      </AppShell>
    );
  }

  if (etapa === "recusada" && pendencia) {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">DECISÃO REGISTRADA</p>
          <h1 className="page-title">A compra não foi feita</h1>
        </div>
        <section className="card">
          <StatusBadge rotulo="Nada foi cobrado" tom="info" icone="check" />
          <p className="body-text">
            O total de {formatarMoeda(pendencia.valorCentavos)} ultrapassou seu limite de{" "}
            {formatarMoeda(pendencia.limitePorCompraCentavos)}, e você escolheu não aprovar. Nada
            foi cobrado. Suas regras continuam iguais.
          </p>
          <Link to="/paciente" className="btn btn-primary" style={{ width: "fit-content" }}>
            Entendi
          </Link>
        </section>
      </AppShell>
    );
  }

  if (!pendencia) {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">ÁREA DO PACIENTE</p>
          <h1 className="page-title">Sem compra pendente</h1>
          <p className="page-subtitle">Não há nenhuma compra aguardando decisão agora.</p>
        </div>
        <Link to="/paciente" className="btn btn-secondary" style={{ width: "fit-content" }}>
          Voltar ao início
        </Link>
      </AppShell>
    );
  }

  if (pendencia.tipo === "NOVO_MANDATO") {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">NOVA AUTORIZAÇÃO NECESSÁRIA</p>
          <h1 className="page-title">Seu limite foi atingido</h1>
          <p className="page-subtitle">
            Esta pendência não pode ser aprovada. Crie uma nova autorização para continuar.
          </p>
        </div>
        <section className="card card-warning">
          <StatusBadge rotulo="Nova autorização necessária" tom="warning" icone="warn" />
          <p className="body-text">{pendencia.motivo}</p>
          <div className="btn-row">
            <Link to="/paciente/autorizacao/nova" className="btn btn-primary">
              Criar nova autorização
            </Link>
            <Link to="/paciente" className="btn btn-secondary">
              Voltar ao início
            </Link>
          </div>
        </section>
      </AppShell>
    );
  }

  if (pendencia.tipo !== "APROVACAO") {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">ÁREA DO PACIENTE</p>
          <h1 className="page-title">Acompanhamento necessário</h1>
          <p className="page-subtitle">Esta pendência não pode ser aprovada como compra.</p>
        </div>
        <section className="card">
          <p className="body-text">{pendencia.motivo}</p>
          <Link to="/paciente" className="btn btn-secondary" style={{ width: "fit-content" }}>
            Voltar ao início
          </Link>
        </section>
      </AppShell>
    );
  }

  const diferencaCentavos = Math.max(0, pendencia.valorCentavos - pendencia.limitePorCompraCentavos);
  const temDetalhamento =
    typeof pendencia.precoCentavos === "number" && typeof pendencia.freteCentavos === "number";

  return (
    <AppShell modo="paciente">
      <div className="page-header">
        <p className="eyebrow">COMPRA QUE PRECISA DA SUA DECISÃO</p>
        <h1 className="page-title">
          {etapa === "revisar"
            ? "Aprovar compra"
            : erroCodigo
              ? "Confira o código"
              : "Confirmar compra"}
        </h1>
        <p className="page-subtitle">
          {etapa === "revisar"
            ? "A compra só acontece se você aprovar o valor total."
            : "Confirme somente se você concordar com esta compra de teste."}
        </p>
      </div>

      <div className="two-col">
        <section className="card">
          <StatusBadge rotulo="Acima do seu limite" tom="warning" icone="warn" />
          <h2 className="card-title">{pendencia.farmacia}</h2>
          <p className="body-text">
            {pendencia.titulo} · {pendencia.quantidade} comprimidos
          </p>

          <div className="kv-list">
            {temDetalhamento && (
              <>
                <div className="kv-row">
                  <span className="body-text">Medicamento</span>
                  <span className="kv-val-strong">{formatarMoeda(pendencia.precoCentavos!)}</span>
                </div>
                <div className="kv-row">
                  <span className="body-text">Frete</span>
                  <span className="kv-val-strong">{formatarMoeda(pendencia.freteCentavos!)}</span>
                </div>
              </>
            )}
            <div className="kv-row">
              <span className="body-text">Total a pagar</span>
              <span className="kv-val-strong">{formatarMoeda(pendencia.valorCentavos)}</span>
            </div>
            <div className="kv-row">
              <span className="body-text">Seu limite por compra</span>
              <span className="kv-val-strong">
                {formatarMoeda(pendencia.limitePorCompraCentavos)}
              </span>
            </div>
          </div>
        </section>

        {etapa === "revisar" ? (
          <section className="card">
            <h2 className="card-title">Você decide</h2>
            <p className="body-text">
              O total está {formatarMoeda(diferencaCentavos)} acima do seu limite. Aprovar esta
              compra não altera suas regras.
            </p>
            <button
              type="button"
              className="btn btn-primary btn-full"
              onClick={() => setEtapa("confirmar")}
            >
              Aprovar e pagar {formatarMoeda(pendencia.valorCentavos)}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-full"
              onClick={() => void handleRecusar()}
            >
              Não comprar
            </button>
          </section>
        ) : (
          <section className="card">
            <h2 className="card-title">Código de 6 números</h2>
            <p className="body-text">
              O total está {formatarMoeda(diferencaCentavos)} acima do seu limite. Aprovar esta
              compra não altera suas regras.
            </p>

            <form className="stack-sm" onSubmit={handleSubmit} style={{ gap: "14px" }}>
              <div className="field">
                <label className="field-label" htmlFor="confirmar-codigo">
                  Código de confirmação
                </label>
                <input
                  id="confirmar-codigo"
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
                  <span>Nada foi cobrado. Use 123456 para tentar de novo.</span>
                </div>
              )}

              {erroCodigo ? (
                <button
                  type="button"
                  className="btn btn-primary btn-full"
                  onClick={() => {
                    setCodigo("123456");
                    void confirmarCompra("123456");
                  }}
                >
                  Usar 123456 e confirmar
                </button>
              ) : (
                <>
                  <button type="submit" className="btn btn-primary btn-full">
                    Confirmar pagamento
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-full"
                    onClick={() => void confirmarCompra("000000")}
                  >
                    Testar código 000000
                  </button>
                </>
              )}

              <button
                type="button"
                className="btn btn-secondary btn-full"
                onClick={() => {
                  setEtapa("revisar");
                  setErroCodigo(false);
                }}
              >
                Voltar à compra
              </button>
            </form>
          </section>
        )}
      </div>
    </AppShell>
  );
}
