import { formatarDecimalPtBr, formatarMoeda } from "../../domain/formatters";
import type { MetricaFaixa } from "../../domain/types";
import { ArrowRightIcon } from "../../components/Icons";

interface KpiResumoCardProps {
  pctManual: MetricaFaixa;
  pctContinuo: MetricaFaixa;
  diasManual: MetricaFaixa;
  diasContinuo: MetricaFaixa;
  gastoTotalManualCentavos: MetricaFaixa;
  gastoTotalContinuoCentavos: MetricaFaixa;
  gastoCompraManualCentavos: MetricaFaixa;
  gastoCompraContinuoCentavos: MetricaFaixa;
  saldoAnualReais: number;
  pacientesSimulacao: number;
  mensalidadeReais: number;
  limiarPercentual: number;
  quantidadeSeeds: number;
  onSimular: () => void;
}

const formatadorBrlInteiro = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
  maximumFractionDigits: 0,
});

function formatarSaldoCompacto(valor: number): string {
  if (valor < 0) {
    return `-${formatadorBrlInteiro.format(Math.abs(valor))}`;
  }
  return `+${formatadorBrlInteiro.format(valor)}`;
}

function formatarMoedaInteira(valor: number): string {
  return formatadorBrlInteiro.format(valor);
}

/**
 * Banner executivo compacto em 4 compartimentos (#231e54 + anel #2dd4bf).
 */
export function KpiResumoCard({
  pctManual,
  pctContinuo,
  diasManual,
  diasContinuo,
  gastoTotalManualCentavos,
  gastoTotalContinuoCentavos,
  gastoCompraManualCentavos,
  gastoCompraContinuoCentavos,
  saldoAnualReais,
  pacientesSimulacao,
  mensalidadeReais,
  limiarPercentual,
  quantidadeSeeds,
  onSimular,
}: KpiResumoCardProps) {
  const deltaPp = pctContinuo.media - pctManual.media;
  const sinalDelta = deltaPp >= 0 ? "+" : "";
  const reducaoDiasPct =
    diasManual.media > 0 ? Math.round((1 - diasContinuo.media / diasManual.media) * 100) : 0;
  const saldoNegativo = saldoAnualReais < 0;

  const raio = 38;
  const circunferencia = 2 * Math.PI * raio;
  const progresso = Math.min(100, Math.max(0, pctContinuo.media));
  const strokeDashoffset = circunferencia * (1 - progresso / 100);

  return (
    <section className="op-bento-banner" aria-labelledby="kpi-principal-titulo">
      <div className="op-bento-cell op-bento-cell-hero">
        <div
          className="op-donut-wrap"
          title={`Faixa (${quantidadeSeeds} seeds): ${formatarDecimalPtBr(pctContinuo.minimo)}% – ${formatarDecimalPtBr(pctContinuo.maximo)}%`}
        >
          <svg
            className="op-donut-svg"
            width="92"
            height="92"
            viewBox="0 0 92 92"
            role="img"
            aria-label={`Adesão no programa Contínuo: ${formatarDecimalPtBr(pctContinuo.media)}%`}
          >
            <circle
              cx="46"
              cy="46"
              r={raio}
              fill="none"
              stroke="var(--color-hero-dot-inactive)"
              strokeWidth="7"
            />
            <circle
              cx="46"
              cy="46"
              r={raio}
              fill="none"
              stroke="var(--color-hero-dot-active)"
              strokeWidth="7"
              strokeLinecap="butt"
              strokeDasharray={circunferencia}
              strokeDashoffset={strokeDashoffset}
              transform="rotate(-90 46 46)"
            />
          </svg>
          <span className="op-donut-value">{formatarDecimalPtBr(pctContinuo.media)}%</span>
        </div>

        <div className="op-bento-copy">
          <h2
            id="kpi-principal-titulo"
            className="op-bento-label"
            aria-label={`Pacientes com remédio em pelo menos ${limiarPercentual}% dos dias`}
          >
            Adesão ≥ {limiarPercentual}% dos dias
          </h2>
          <p className="op-bento-stat op-bento-stat-hero op-bento-teal">
            {sinalDelta}
            {formatarDecimalPtBr(deltaPp)} p.p.
          </p>
          <p className="op-bento-sub">
            vs. {formatarDecimalPtBr(pctManual.media)}% no manual
          </p>
        </div>
      </div>

      <div className="op-bento-cell">
        <span className="op-bento-label">Dias sem remédio/mês</span>
        <p className="op-bento-stat">
          {formatarDecimalPtBr(diasContinuo.media)}
          <span className="op-bento-unit"> dia</span>
        </p>
        <p className="op-bento-sub">
          <span className="op-bento-teal-inline">−{reducaoDiasPct}%</span> vs.{" "}
          {formatarDecimalPtBr(diasManual.media)} manual
        </p>
      </div>

      <div
        className="op-bento-cell"
        title="Total gasto na farmácia em 6 meses por paciente. Cada compra é mais barata no Contínuo, mas o total semestral é maior porque há menos abandono."
      >
        <span className="op-bento-label">Gasto em remédios / pac. (6m)</span>
        <p className="op-bento-stat">{formatarMoeda(gastoTotalContinuoCentavos.media)}</p>
        <p className="op-bento-sub">
          {formatarMoeda(gastoCompraContinuoCentavos.media)}/compra · manual{" "}
          {formatarMoeda(gastoCompraManualCentavos.media)}
        </p>
        <p className="op-bento-sub-muted">
          Manual (6m): {formatarMoeda(gastoTotalManualCentavos.media)} (menos caixas)
        </p>
      </div>

      <div className="op-bento-cell">
        <span className="op-bento-label">Saldo anual estimado</span>
        <p className={`op-bento-stat${saldoNegativo ? " op-bento-danger" : " op-bento-teal"}`}>
          {formatarSaldoCompacto(saldoAnualReais)}
        </p>
        <p className="op-bento-sub-muted">
          {pacientesSimulacao.toLocaleString("pt-BR")} pac. ·{" "}
          {formatarMoedaInteira(mensalidadeReais)}/mês
        </p>
        <button type="button" className="op-bento-action" onClick={onSimular}>
          <span>Simular</span>
          <ArrowRightIcon size={14} />
        </button>
      </div>
    </section>
  );
}
