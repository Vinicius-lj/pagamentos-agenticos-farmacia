import { useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { AppShell } from "../../components/AppShell";
import { LockIcon } from "../../components/Icons";
import { formatarDecimalPtBr, formatarMoeda } from "../../domain/formatters";
import type { IndicadoresOperadora } from "../../domain/types";
import { KpiResumoCard } from "./KpiResumoCard";

export function PainelOperadoraPage() {
  const { store } = useAppServices();
  const [dados, setDados] = useState<IndicadoresOperadora | null>(null);

  useEffect(() => {
    void store.operadora.obterIndicadores().then(setDados);
  }, [store]);

  if (!dados) {
    return (
      <AppShell modo="operadora" rodapeTexto="Somente dados agregados e fictícios.">
        <p className="body-text">Carregando indicadores…</p>
      </AppShell>
    );
  }

  const maxMensal = Math.max(
    1,
    ...dados.evolucaoMensal.map((m) => m.diasSemRemedioManual),
  );

  return (
    <AppShell modo="operadora" rodapeTexto="Somente dados agregados e fictícios.">
      <div className="page-header">
        <p className="eyebrow">ÁREA DA OPERADORA / VISÃO AGREGADA</p>
        <h1 className="page-title">Painel da operadora</h1>
        <p className="page-subtitle">
          Compare a reposição manual e o Contínuo ao longo de seis meses.
        </p>
      </div>

      <KpiResumoCard
        diasManual={dados.diasSemRemedioManualMes}
        diasContinuo={dados.diasSemRemedioContinuoMes}
        populacao={dados.populacaoSimulada}
      />

      <div className="three-col">
        <section className="card" style={{ gap: "6px" }}>
          <span className="kv-key" style={{ fontSize: "16px" }}>
            Pacientes
          </span>
          <p className="kpi-stat">{dados.populacaoSimulada}</p>
          <span className="small-note">Na população simulada</span>
        </section>

        <section className="card" style={{ gap: "6px" }}>
          <span className="kv-key" style={{ fontSize: "16px" }}>
            Compras
          </span>
          <p className="kpi-stat">{dados.totalCompras}</p>
          <span className="small-note">Ao longo de seis meses</span>
        </section>

        <section className="card" style={{ gap: "6px" }}>
          <span className="kv-key" style={{ fontSize: "16px" }}>
            Gasto médio · Contínuo
          </span>
          <p className="kpi-stat">{formatarMoeda(dados.gastoMedioContinuoCentavos)}</p>
          <span className="small-note">
            Contra {formatarMoeda(dados.gastoMedioManualCentavos)} no manual
          </span>
        </section>
      </div>

      <div className="two-col stretch">
        <section className="card" aria-labelledby="mes-a-mes-titulo">
          <h2 id="mes-a-mes-titulo" className="card-title">
            Mês a mês
          </h2>
          <p className="card-subtitle">Dias sem remédio na reposição manual</p>
          <div className="stack-sm" style={{ gap: "14px", paddingTop: "6px" }}>
            {dados.evolucaoMensal.map((m) => {
              const larguraPct = Math.round((m.diasSemRemedioManual / maxMensal) * 100);
              return (
                <div key={m.mes} className="bar-row">
                  <span className="bar-label">{m.mes}</span>
                  <div className="progress-track" style={{ height: "10px" }}>
                    <div
                      className="progress-fill neutral"
                      style={{ width: `${larguraPct}%` }}
                    />
                  </div>
                  <span className="bar-value">{m.diasSemRemedioManual}</span>
                </div>
              );
            })}
          </div>
        </section>

        <section className="card" aria-labelledby="por-regiao-titulo">
          <h2 id="por-regiao-titulo" className="card-title">
            Por região
          </h2>
          <p className="card-subtitle">Dias por paciente ao mês, no manual</p>
          <div className="stack-sm">
            {dados.regioes.map((r) =>
              r.oculta ? (
                <div key={r.regiao} className="region-row hidden-group">
                  <span className="kv-val-strong">{r.regiao}</span>
                  <div
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "6px",
                      color: "var(--color-text-secondary)",
                      fontSize: "14px",
                    }}
                  >
                    <LockIcon size={14} />
                    <span>Oculto para proteger a privacidade</span>
                  </div>
                </div>
              ) : (
                <div key={r.regiao} className="region-row">
                  <div className="kv-stack">
                    <span className="kv-val-strong">{r.regiao}</span>
                    <span className="small-note">{r.pacientes} pacientes</span>
                  </div>
                  <span className="kv-val-strong">
                    {formatarDecimalPtBr(r.diasSemRemedioMes ?? 0)}
                  </span>
                </div>
              ),
            )}
          </div>
        </section>
      </div>
    </AppShell>
  );
}
