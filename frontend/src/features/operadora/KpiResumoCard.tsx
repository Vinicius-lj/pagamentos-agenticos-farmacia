import { formatarDecimalPtBr } from "../../domain/formatters";
import type { MetricaFaixa } from "../../domain/types";

interface KpiResumoCardProps {
  pctManual: MetricaFaixa;
  pctContinuo: MetricaFaixa;
  populacao: number;
  limiarPercentual: number;
  quantidadeSeeds: number;
}

function formatarFaixaPct(faixa: MetricaFaixa): string {
  return `${formatarDecimalPtBr(faixa.minimo)}% – ${formatarDecimalPtBr(faixa.maximo)}%`;
}

/**
 * Hero executivo no mesmo vocabulário visual do Início do paciente
 * (#231e54 + bandeja #352d70 + destaque #2dd4bf).
 */
export function KpiResumoCard({
  pctManual,
  pctContinuo,
  populacao,
  limiarPercentual,
  quantidadeSeeds,
}: KpiResumoCardProps) {
  const deltaPp = pctContinuo.media - pctManual.media;
  const sinalDelta = deltaPp >= 0 ? "+" : "";

  return (
    <section className="card card-hero-dark op-hero" aria-labelledby="kpi-principal-titulo">
      <div className="op-hero-grid">
        <div className="op-hero-left">
          <span className="op-hero-pill">Meta PDC ≥ {limiarPercentual}%</span>
          <h2 id="kpi-principal-titulo" className="op-hero-title">
            Pacientes com remédio em pelo menos {limiarPercentual}% dos dias
          </h2>
          <div className="op-hero-stat-row">
            <p className="op-hero-big">{formatarDecimalPtBr(pctContinuo.media)}%</p>
            <span className="op-hero-delta">
              {sinalDelta}
              {formatarDecimalPtBr(deltaPp)} p.p. vs. manual
            </span>
          </div>
          <p className="op-hero-caption">
            No programa Contínuo em {populacao} beneficiários, contra{" "}
            {formatarDecimalPtBr(pctManual.media)}% na reposição manual nos últimos 6 meses.
          </p>
        </div>

        <div className="op-hero-tray">
          <div className="op-hero-tray-head">
            <span>Comparativo de cobertura</span>
            <span>Meta: {limiarPercentual}%</span>
          </div>

          <div className="op-hero-bar-group">
            <div className="op-hero-bar-label">
              <span>Programa Contínuo</span>
              <strong>{formatarDecimalPtBr(pctContinuo.media)}%</strong>
            </div>
            <div className="op-hero-track" aria-hidden="true">
              <div
                className="op-hero-target-line"
                style={{ left: `${limiarPercentual}%` }}
              />
              <div
                className="op-hero-fill-continuo"
                style={{ width: `${Math.min(100, Math.max(0, pctContinuo.media))}%` }}
              />
            </div>
            <span className="op-hero-bar-note">
              Faixa ({quantidadeSeeds} seeds): {formatarFaixaPct(pctContinuo)}
            </span>
          </div>

          <div className="op-hero-bar-group">
            <div className="op-hero-bar-label">
              <span>Reposição manual</span>
              <strong>{formatarDecimalPtBr(pctManual.media)}%</strong>
            </div>
            <div className="op-hero-track" aria-hidden="true">
              <div
                className="op-hero-target-line"
                style={{ left: `${limiarPercentual}%` }}
              />
              <div
                className="op-hero-fill-manual"
                style={{ width: `${Math.min(100, Math.max(0, pctManual.media))}%` }}
              />
            </div>
            <span className="op-hero-bar-note">
              Faixa ({quantidadeSeeds} seeds): {formatarFaixaPct(pctManual)}
            </span>
          </div>
        </div>
      </div>
    </section>
  );
}
