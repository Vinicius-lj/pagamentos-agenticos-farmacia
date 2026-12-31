import { useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { Link } from "../../app/router";
import { AppShell } from "../../components/AppShell";
import { CheckCircleIcon, ClockIcon, WarningIcon, XCircleIcon } from "../../components/Icons";
import { StatusBadge } from "../../components/StatusBadge";
import { apresentarSituacaoCompra, formatarMoeda } from "../../domain/formatters";
import type { CompraDetalhe } from "../../domain/types";

export function ComprovantePage({ compraId }: { compraId: string }) {
  const { store } = useAppServices();
  const [compra, setCompra] = useState<CompraDetalhe | null | undefined>(undefined);
  const [erro, setErro] = useState<string | null>(null);
  const [verPagamento, setVerPagamento] = useState(false);

  useEffect(() => {
    setErro(null);
    void store.paciente
      .obterCompra(compraId)
      .then((res) => setCompra(res))
      .catch((e) => {
        setErro(e instanceof Error && e.message ? e.message : "Não foi possível carregar o comprovante.");
        setCompra(null);
      });
  }, [store, compraId]);

  if (compra === undefined) {
    return (
      <AppShell modo="paciente">
        <p className="body-text">Carregando…</p>
      </AppShell>
    );
  }

  if (!compra) {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">HISTÓRICO</p>
          <h1 className="page-title">Compra não encontrada</h1>
        </div>
        {erro && (
          <div className="alert-box alert-error" role="alert">
            <span>{erro}</span>
          </div>
        )}
        <Link to="/paciente/historico" className="btn btn-secondary" style={{ width: "fit-content" }}>
          Voltar ao histórico
        </Link>
      </AppShell>
    );
  }

  const estado = apresentarSituacaoCompra(compra);
  const temDetalhamento =
    typeof compra.precoCentavos === "number" && typeof compra.freteCentavos === "number";

  if (verPagamento) {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">PAGAMENTO SIMULADO</p>
          <h1 className="page-title">Pagamento de teste</h1>
          <p className="page-subtitle">Não houve movimentação financeira real.</p>
        </div>

        <section className="card">
          <StatusBadge
            rotulo="Pagamento confirmado na simulação"
            tom="success"
            icone="check"
          />
          <p className="body-text">
            Este registro demonstra como o comprovante se conecta ao pagamento. Não é um recibo
            bancário.
          </p>

          {compra.transacao && (
            <div className="kv-stack">
              <span className="kv-key">Identificador da transação (Base Sepolia · testnet)</span>
              <div className="hash-box">{compra.transacao}</div>
            </div>
          )}

          <div className="btn-row">
            {compra.exploradorUrl && (
              <a
                href={compra.exploradorUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="btn btn-primary"
              >
                Abrir no explorador (Base Sepolia) ↗
              </a>
            )}
            <button
              type="button"
              className="btn btn-secondary"
              onClick={() => setVerPagamento(false)}
            >
              Voltar ao comprovante
            </button>
          </div>
        </section>
      </AppShell>
    );
  }

  return (
    <AppShell modo="paciente">
      <div className="page-header">
        <p className="eyebrow">HISTÓRICO / PEDIDO {compra.codigoPedido}</p>
        <h1 className="page-title">Comprovante</h1>
        <p className="page-subtitle">
          {compra.dataTexto} · {compra.farmacia}
        </p>
      </div>

      <div className="two-col">
        <section className="card">
          <StatusBadge rotulo={estado.rotulo} tom={estado.tom} icone={estado.icone} />

          {estado.mensagemApoio && (
            <p className="body-text" style={{ color: "var(--color-text)" }}>
              {estado.mensagemApoio}
            </p>
          )}

          <h2 className="card-title">Itens e valores</h2>
          <p className="body-text">
            {compra.produtoTitulo} · {compra.quantidade} comprimidos
          </p>

          <div className="kv-list">
            {temDetalhamento && (
              <>
                <div className="kv-row">
                  <span className="body-text">Medicamento</span>
                  <span className="kv-val-strong">{formatarMoeda(compra.precoCentavos!)}</span>
                </div>
                <div className="kv-row">
                  <span className="body-text">Frete</span>
                  <span className="kv-val-strong">{formatarMoeda(compra.freteCentavos!)}</span>
                </div>
              </>
            )}
            <div className="kv-row">
              <span className="body-text">
                {compra.situacao === "LIBERADA" ? "Total da oferta" : "Total"}
              </span>
              <span className="kv-val-strong">{formatarMoeda(compra.valorCentavos)}</span>
            </div>
          </div>

          <div className="kv-stack">
            <span className="kv-val-strong">Entrega prevista</span>
            <span className="card-subtitle">{compra.entregaPrevistaTexto}</span>
          </div>

          <div className="kv-stack">
            <span className="kv-val-strong">Por que esta oferta foi escolhida?</span>
            <span className="card-subtitle">{compra.justificativa}</span>
          </div>

          {compra.transacao && (
            <button
              type="button"
              className="btn btn-secondary btn-full"
              onClick={() => setVerPagamento(true)}
            >
              Ver pagamento de teste
            </button>
          )}
        </section>

        <section className="card">
          <h2 className="card-title">Etapas do pedido</h2>
          <div className="stack-sm">
            {compra.etapas.map((etapa) => {
              const Icone = etapa.concluida
                ? CheckCircleIcon
                : etapa.atual && compra.situacao === "PAGAMENTO_INCERTO"
                  ? ClockIcon
                  : etapa.atual && compra.situacao === "PENDENCIA"
                    ? WarningIcon
                    : compra.situacao === "LIBERADA"
                      ? XCircleIcon
                      : ClockIcon;
              const cor = etapa.concluida
                ? "#0F766E"
                : compra.situacao === "PENDENCIA"
                  ? "#92400E"
                  : compra.situacao === "LIBERADA"
                    ? "#B91C1C"
                    : "#4F46E5";
              return (
                <div
                  key={etapa.label}
                  className={`step-row${etapa.atual ? " current" : ""}`}
                >
                  <Icone size={18} color={cor} style={{ flexShrink: 0 }} />
                  <span>{etapa.label}</span>
                </div>
              );
            })}
          </div>

          <Link to="/paciente/historico" className="btn btn-secondary btn-full">
            Voltar ao histórico
          </Link>
        </section>
      </div>
    </AppShell>
  );
}
