import { useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { Link } from "../../app/router";
import { AppShell } from "../../components/AppShell";
import { ChevronRightIcon } from "../../components/Icons";
import { StatusBadge } from "../../components/StatusBadge";
import { apresentarSituacaoCompra } from "../../domain/formatters";
import type { CompraDetalhe } from "../../domain/types";

function LinhaCompra({ compra }: { compra: CompraDetalhe }) {
  const estado = apresentarSituacaoCompra(compra);
  return (
    <Link to={`/paciente/compras/${encodeURIComponent(compra.id)}`} className="compra-row">
      <span className="compra-date">{compra.dataTexto}</span>
      <span className="compra-farmacia">{compra.farmacia}</span>
      <div className="compra-trailing">
        <StatusBadge rotulo={estado.rotulo} tom={estado.tom} icone={estado.icone} />
        <span className="kv-val-strong">{estado.valorLista}</span>
        <ChevronRightIcon size={16} color="#4F46E5" />
      </div>
    </Link>
  );
}

export function HistoricoPage() {
  const { store } = useAppServices();
  const [compras, setCompras] = useState<CompraDetalhe[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    setErro(null);
    void store.paciente
      .listarCompras()
      .then(setCompras)
      .catch((e) => {
        setErro(e instanceof Error && e.message ? e.message : "Não foi possível carregar o histórico.");
        setCompras([]);
      });
  }, [store]);

  const lista = compras ?? [];
  const principais = lista.filter((c) => !c.exemploIndependente);
  const exemplos = lista.filter((c) => c.exemploIndependente);

  return (
    <AppShell modo="paciente">
      <div className="page-header">
        <p className="eyebrow">ACOMPANHAMENTO</p>
        <h1 className="page-title">Histórico</h1>
        <p className="page-subtitle">Confira as compras e os comprovantes da reposição.</p>
      </div>

      {erro && (
        <div className="alert-box alert-error" role="alert">
          <span>{erro}</span>
        </div>
      )}

      <section className="card" aria-label="Suas compras">
        {compras === null ? (
          <p className="body-text">Carregando…</p>
        ) : principais.length > 0 ? (
          <div className="stack-sm">
            {principais.map((c) => (
              <LinhaCompra key={c.id} compra={c} />
            ))}
          </div>
        ) : (
          <p className="body-text">Nenhuma compra registrada até agora.</p>
        )}
      </section>

      {exemplos.length > 0 && (
        <section className="card card-soft-indigo" aria-labelledby="outras-situacoes-titulo">
          <h2 id="outras-situacoes-titulo" className="card-title">
            Outras situações de compra
          </h2>
          <p className="card-subtitle">
            Exemplos independentes para testar os estados de pagamento.
          </p>
          <div className="stack-sm">
            {exemplos.map((c) => (
              <LinhaCompra key={c.id} compra={c} />
            ))}
          </div>
        </section>
      )}
    </AppShell>
  );
}
