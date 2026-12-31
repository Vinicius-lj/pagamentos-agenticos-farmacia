import { useCallback, useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { AppShell } from "../../components/AppShell";
import { ArrowRightIcon, InfoIcon, LockIcon } from "../../components/Icons";
import { formatarDecimalPtBr, formatarMoeda } from "../../domain/formatters";
import { descreverRegiao } from "../../domain/privacidade";
import type { IndicadoresOperadora, MetricaFaixa } from "../../domain/types";
import { calcularEstimativaViabilidade } from "../../domain/viabilidade";
import { KpiResumoCard } from "./KpiResumoCard";

type AbaPainel = "executiva" | "viabilidade" | "metodologia";

const formatadorBrl = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
});

function formatarReais(valor: number): string {
  return formatadorBrl.format(valor);
}

function formatarFaixaDecimal(faixa: MetricaFaixa): string {
  return `${formatarDecimalPtBr(faixa.minimo)}–${formatarDecimalPtBr(faixa.maximo)}`;
}

function lerNumero(texto: string, fallback: number): number {
  const normalizado = texto.replace(",", ".");
  const valor = Number.parseFloat(normalizado);
  return Number.isFinite(valor) && valor >= 0 ? valor : fallback;
}

export function PainelOperadoraPage() {
  const { store } = useAppServices();
  const [dados, setDados] = useState<IndicadoresOperadora | null>(null);
  const [erroCarga, setErroCarga] = useState<string | null>(null);
  const [abaAtiva, setAbaAtiva] = useState<AbaPainel>("executiva");

  const [pacientesInput, setPacientesInput] = useState("1000");
  const [mensalidadeInput, setMensalidadeInput] = useState("10");
  const [custoInternacaoInput, setCustoInternacaoInput] = useState("8000");
  const [taxaInternacaoPctInput, setTaxaInternacaoPctInput] = useState("15");
  const [reducaoEsperadaPctInput, setReducaoEsperadaPctInput] = useState("25");

  const carregarIndicadores = useCallback(async () => {
    setErroCarga(null);
    try {
      const resposta = await store.operadora.obterIndicadores();
      setDados(resposta);
      const p = resposta.viabilidadePadrao.premissas;
      setPacientesInput(String(p.pacientes));
      setMensalidadeInput(String(p.mensalidadeReais));
      setCustoInternacaoInput(String(p.custoInternacaoReais));
      setTaxaInternacaoPctInput(String(p.taxaInternacaoAnual * 100));
      setReducaoEsperadaPctInput(String(p.reducaoEsperada * 100));
    } catch (erro) {
      setErroCarga(
        erro instanceof Error && erro.message
          ? erro.message
          : "Não foi possível carregar os indicadores agora.",
      );
    }
  }, [store]);

  useEffect(() => {
    void carregarIndicadores();
  }, [carregarIndicadores]);

  if (erroCarga) {
    return (
      <AppShell modo="operadora" rodapeTexto="Somente dados agregados e fictícios.">
        <div className="page-header">
          <p className="eyebrow">SAÚDE POPULACIONAL · PROGRAMA CONTÍNUO</p>
          <h1 className="page-title">Não foi possível carregar</h1>
        </div>
        <div className="alert-box alert-error" role="alert">
          <strong>Erro ao consultar indicadores</strong>
          <span>{erroCarga}</span>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          style={{ width: "fit-content" }}
          onClick={() => void carregarIndicadores()}
        >
          Tentar novamente
        </button>
      </AppShell>
    );
  }

  if (!dados) {
    return (
      <AppShell modo="operadora" rodapeTexto="Somente dados agregados e fictícios.">
        <p className="body-text">Carregando indicadores…</p>
      </AppShell>
    );
  }

  const restaurarPremissasPadrao = () => {
    const p = dados.viabilidadePadrao.premissas;
    setPacientesInput(String(p.pacientes));
    setMensalidadeInput(String(p.mensalidadeReais));
    setCustoInternacaoInput(String(p.custoInternacaoReais));
    setTaxaInternacaoPctInput(String(p.taxaInternacaoAnual * 100));
    setReducaoEsperadaPctInput(String(p.reducaoEsperada * 100));
  };

  const maxMensal = Math.max(
    1,
    ...dados.evolucaoMensal.map((m) => Math.max(m.diasSemRemedioManual, m.diasSemRemedioContinuo)),
  );

  const premissasAtuais = {
    pacientes: lerNumero(pacientesInput, dados.viabilidadePadrao.premissas.pacientes),
    mensalidadeReais: lerNumero(
      mensalidadeInput,
      dados.viabilidadePadrao.premissas.mensalidadeReais,
    ),
    custoInternacaoReais: lerNumero(
      custoInternacaoInput,
      dados.viabilidadePadrao.premissas.custoInternacaoReais,
    ),
    taxaInternacaoAnual:
      lerNumero(taxaInternacaoPctInput, dados.viabilidadePadrao.premissas.taxaInternacaoAnual * 100) /
      100,
    reducaoEsperada:
      lerNumero(
        reducaoEsperadaPctInput,
        dados.viabilidadePadrao.premissas.reducaoEsperada * 100,
      ) / 100,
  };

  const estimativa = calcularEstimativaViabilidade({
    ...premissasAtuais,
    pctAderentesContinuo: dados.pctAderentesContinuo.media,
    pctAderentesManual: dados.pctAderentesManual.media,
  });

  const saldoNegativo = estimativa.saldoAnualReais < 0;
  const reducaoDiasPct =
    dados.diasSemRemedioManualMes.media > 0
      ? Math.round(
          (1 - dados.diasSemRemedioContinuoMes.media / dados.diasSemRemedioManualMes.media) * 100,
        )
      : 0;
  const primeiroMesContinuo = dados.evolucaoMensal[0]?.diasSemRemedioContinuo ?? 0;
  const ultimoMesContinuo =
    dados.evolucaoMensal[dados.evolucaoMensal.length - 1]?.diasSemRemedioContinuo ?? 0;

  return (
    <AppShell modo="operadora" rodapeTexto="Somente dados agregados e fictícios.">
      <div className="op-header-block">
        <div className="op-header-row">
          <div className="page-header" style={{ gap: "8px" }}>
            <p className="eyebrow">SAÚDE POPULACIONAL · PROGRAMA CONTÍNUO</p>
            <h1 className="page-title">Painel da operadora</h1>
            <p className="page-subtitle">
              Acompanhamento agregado de adesão medicamentosa em crônicos nos últimos 6 meses.
            </p>
          </div>

          <div className="op-meta-pills" aria-label="Resumo da população">
            <span className="op-pill">{dados.populacaoSimulada} beneficiários</span>
            <span className="op-pill">Meta PDC ≥ {dados.limiarAdesaoPercentual}%</span>
            <span className="op-pill op-pill-lgpd">
              <LockIcon size={14} />
              <span>Protegido por LGPD</span>
            </span>
          </div>
        </div>

        <nav className="op-tabs" role="tablist" aria-label="Seções do painel da operadora">
          <button
            type="button"
            role="tab"
            id="tab-executiva"
            aria-selected={abaAtiva === "executiva"}
            aria-controls="panel-executiva"
            className={`op-tab${abaAtiva === "executiva" ? " active" : ""}`}
            onClick={() => setAbaAtiva("executiva")}
          >
            Visão executiva
          </button>
          <button
            type="button"
            role="tab"
            id="tab-viabilidade"
            aria-selected={abaAtiva === "viabilidade"}
            aria-controls="panel-viabilidade"
            className={`op-tab${abaAtiva === "viabilidade" ? " active" : ""}`}
            onClick={() => setAbaAtiva("viabilidade")}
          >
            Viabilidade financeira
          </button>
          <button
            type="button"
            role="tab"
            id="tab-metodologia"
            aria-selected={abaAtiva === "metodologia"}
            aria-controls="panel-metodologia"
            className={`op-tab${abaAtiva === "metodologia" ? " active" : ""}`}
            onClick={() => setAbaAtiva("metodologia")}
          >
            Metodologia e cenários
          </button>
        </nav>
      </div>

      {abaAtiva === "executiva" && (
        <div
          id="panel-executiva"
          role="tabpanel"
          aria-labelledby="tab-executiva"
          className="stack-lg"
        >
          <KpiResumoCard
            pctManual={dados.pctAderentesManual}
            pctContinuo={dados.pctAderentesContinuo}
            populacao={dados.populacaoSimulada}
            limiarPercentual={dados.limiarAdesaoPercentual}
            quantidadeSeeds={dados.quantidadeSeeds}
          />

          <div className="three-col">
            <section className="card op-kpi-card">
              <div className="op-kpi-top">
                <span className="kv-key">Dias sem remédio / mês</span>
                <span className="op-delta-chip success">−{reducaoDiasPct}%</span>
              </div>
              <p className="kpi-stat" style={{ color: "var(--color-text)" }}>
                {formatarDecimalPtBr(dados.diasSemRemedioContinuoMes.media)}
                <span className="op-kpi-unit"> dia</span>
              </p>
              <span className="small-note">
                Por beneficiário no Contínuo · Manual:{" "}
                <strong>{formatarDecimalPtBr(dados.diasSemRemedioManualMes.media)} dias</strong>
              </span>
            </section>

            <section className="card op-kpi-card">
              <div className="op-kpi-top">
                <span className="kv-key">Gasto total por paciente (6m)</span>
              </div>
              <p className="kpi-stat">
                {formatarMoeda(dados.gastoTotalPacienteContinuoCentavos.media)}
              </p>
              <span className="small-note">
                Contínuo ({formatarMoeda(dados.gastoTotalPacienteContinuoCentavos.minimo)}–
                {formatarMoeda(dados.gastoTotalPacienteContinuoCentavos.maximo)}) · Manual{" "}
                <strong>{formatarMoeda(dados.gastoTotalPacienteManualCentavos.media)}</strong>
              </span>
              <span className="small-note">
                Por compra (secundário): Contínuo{" "}
                {formatarMoeda(dados.gastoMedioContinuoCentavos.media)} · Manual{" "}
                {formatarMoeda(dados.gastoMedioManualCentavos.media)}
              </span>
            </section>

            <section
              className={`card op-kpi-card${saldoNegativo ? " op-kpi-card-danger" : " op-kpi-card-success"}`}
            >
              <div className="op-kpi-top">
                <span className="kv-key" style={{ color: "inherit" }}>
                  Saldo anual (estimativa)
                </span>
                <span className={`op-delta-chip${saldoNegativo ? " danger" : " success"}`}>
                  {saldoNegativo ? "Abaixo do equilíbrio" : "Acima do equilíbrio"}
                </span>
              </div>
              <p
                className="kpi-stat"
                style={{
                  color: saldoNegativo ? "var(--color-danger-ink)" : "var(--color-success-ink)",
                  fontSize: "34px",
                }}
              >
                {formatarReais(estimativa.saldoAnualReais)}
              </p>
              <span className="small-note" style={{ color: "inherit", opacity: 0.9 }}>
                {premissasAtuais.pacientes.toLocaleString("pt-BR")} beneficiários ·{" "}
                {formatarReais(premissasAtuais.mensalidadeReais)}/mês
                {estimativa.mensalidadeEquilibrioReais !== null
                  ? ` · Equilíbrio: ${formatarReais(estimativa.mensalidadeEquilibrioReais)}/mês`
                  : ""}
              </span>
              <button
                type="button"
                className="op-link-btn"
                onClick={() => setAbaAtiva("viabilidade")}
              >
                <span>Simular premissas</span>
                <ArrowRightIcon size={15} />
              </button>
            </section>
          </div>

          <div className="two-col stretch">
            <section className="card" aria-labelledby="mes-a-mes-titulo">
              <div className="op-section-head">
                <div className="stack-sm" style={{ gap: "4px" }}>
                  <h2 id="mes-a-mes-titulo" className="card-title">
                    Evolução mensal de lacunas
                  </h2>
                  <p className="card-subtitle">
                    Dias sem remédio por beneficiário em cada mês
                  </p>
                </div>
                <div className="op-legend" aria-hidden="true">
                  <span className="op-legend-item">
                    <span className="op-legend-dot manual" />
                    Manual
                  </span>
                  <span className="op-legend-item">
                    <span className="op-legend-dot continuo" />
                    Contínuo
                  </span>
                </div>
              </div>

              <div className="stack-sm" style={{ gap: "14px", paddingTop: "6px" }}>
                {dados.evolucaoMensal.map((m) => {
                  const larguraManual = Math.round((m.diasSemRemedioManual / maxMensal) * 100);
                  const larguraContinuo = Math.round((m.diasSemRemedioContinuo / maxMensal) * 100);
                  return (
                    <div key={m.mes} className="op-month-row">
                      <span className="bar-label bar-label-wide">{m.mes}</span>
                      <div className="op-month-bars">
                        <div className="bar-row">
                          <div className="progress-track" style={{ height: "10px" }}>
                            <div
                              className="progress-fill neutral"
                              style={{ width: `${larguraManual}%` }}
                            />
                          </div>
                          <span className="bar-value bar-value-wide">
                            M {formatarDecimalPtBr(m.diasSemRemedioManual)}
                          </span>
                        </div>
                        <div className="bar-row">
                          <div className="progress-track" style={{ height: "10px" }}>
                            <div
                              className="progress-fill op-fill-teal"
                              style={{ width: `${larguraContinuo}%` }}
                            />
                          </div>
                          <span className="bar-value bar-value-wide">
                            C {formatarDecimalPtBr(m.diasSemRemedioContinuo)}
                          </span>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              <p className="small-note op-inline-note">
                No Contínuo, os dias sem remédio sobem de{" "}
                <strong>{formatarDecimalPtBr(primeiroMesContinuo)}</strong> (Mês 1) para{" "}
                <strong>{formatarDecimalPtBr(ultimoMesContinuo)}</strong> (Mês 6) conforme acumulam
                revogações e desistências.
              </p>
            </section>

            <section className="card" aria-labelledby="por-regiao-titulo">
              <div className="stack-sm" style={{ gap: "4px" }}>
                <h2 id="por-regiao-titulo" className="card-title">
                  Desempenho por regional
                </h2>
                <p className="card-subtitle">
                  Supressão aplicada no backend (grupos &lt; {dados.minimoPacientesVisivel} e
                  proteção contra subtração).
                </p>
              </div>

              <div className="stack-sm">
                {dados.regioes.map((item) => {
                  const r = descreverRegiao(item);
                  return r.oculta ? (
                    <div key={r.regiao} className="op-region-hidden">
                      <span className="kv-val-strong">{r.regiao}</span>
                      <div className="op-region-lock">
                        <LockIcon size={14} />
                        <span>{r.mensagem}</span>
                      </div>
                    </div>
                  ) : (
                    <div key={r.regiao} className="op-region-card">
                      <div className="op-region-top">
                        <div className="kv-stack" style={{ gap: "1px" }}>
                          <span className="kv-val-strong">{r.regiao}</span>
                          <span className="small-note">{r.pacientes} pacientes</span>
                        </div>
                        <div className="kv-stack" style={{ textAlign: "right", gap: "1px" }}>
                          <span className="op-region-score">
                            C {formatarDecimalPtBr(r.pctAderentesContinuo)}%
                          </span>
                          <span className="small-note">
                            Manual {formatarDecimalPtBr(r.pctAderentesManual)}%
                          </span>
                        </div>
                      </div>
                      <div className="op-region-bar-track" aria-hidden="true">
                        <div
                          className="op-region-bar-fill"
                          style={{ width: `${Math.min(100, r.pctAderentesContinuo)}%` }}
                        />
                      </div>
                      <span className="small-note">
                        Dias sem remédio/mês: Contínuo{" "}
                        {formatarDecimalPtBr(r.diasSemRemedioContinuoMes)} · Manual{" "}
                        {formatarDecimalPtBr(r.diasSemRemedioManualMes)}
                      </span>
                    </div>
                  );
                })}
              </div>
            </section>
          </div>

          <section className="op-footnote-bar" aria-label="Nota de transparência">
            <div className="op-footnote-text">
              <InfoIcon size={18} style={{ flexShrink: 0, color: "var(--color-primary)" }} />
              <span>
                Indicadores de <strong>simulação com regra em código (não usa LLM)</strong>,
                medindo posse do remédio em 6 meses e não comprovação de redução de internações.
              </span>
            </div>
            <button
              type="button"
              className="btn btn-secondary op-footnote-btn"
              onClick={() => setAbaAtiva("metodologia")}
            >
              <span>Ver metodologia e cenários</span>
              <ArrowRightIcon size={15} />
            </button>
          </section>
        </div>
      )}

      {abaAtiva === "viabilidade" && (
        <div
          id="panel-viabilidade"
          role="tabpanel"
          aria-labelledby="tab-viabilidade"
          className="stack-lg"
        >
          <section className="card" aria-labelledby="viabilidade-titulo">
            <div className="op-section-head">
              <div className="stack-sm" style={{ gap: "4px" }}>
                <h2 id="viabilidade-titulo" className="card-title">
                  Estimativa de economia potencial e ponto de equilíbrio
                </h2>
                <p className="card-subtitle">
                  Estimativa anual com premissas editáveis. O MVP mede posse do remédio em 6 meses
                  e não comprova redução de internações.
                </p>
              </div>
              <button
                type="button"
                className="btn btn-secondary op-footnote-btn"
                onClick={restaurarPremissasPadrao}
              >
                Restaurar padrão
              </button>
            </div>

            <div className="premises-grid">
              <label className="field">
                <span className="field-label">Pacientes ativos</span>
                <input
                  type="number"
                  min="1"
                  step="10"
                  className="field-input"
                  value={pacientesInput}
                  onChange={(e) => setPacientesInput(e.target.value)}
                />
              </label>
              <label className="field">
                <span className="field-label">Mensalidade (R$/mês)</span>
                <input
                  type="number"
                  min="0"
                  step="1"
                  className="field-input"
                  value={mensalidadeInput}
                  onChange={(e) => setMensalidadeInput(e.target.value)}
                />
              </label>
              <label className="field">
                <span className="field-label">Custo de internação (R$)</span>
                <input
                  type="number"
                  min="0"
                  step="500"
                  className="field-input"
                  value={custoInternacaoInput}
                  onChange={(e) => setCustoInternacaoInput(e.target.value)}
                />
              </label>
              <label className="field">
                <span className="field-label">Taxa anual de internação (%)</span>
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="1"
                  className="field-input"
                  value={taxaInternacaoPctInput}
                  onChange={(e) => setTaxaInternacaoPctInput(e.target.value)}
                />
              </label>
              <label className="field">
                <span className="field-label">Redução esperada (%)</span>
                <input
                  type="number"
                  min="0"
                  max="100"
                  step="1"
                  className="field-input"
                  value={reducaoEsperadaPctInput}
                  onChange={(e) => setReducaoEsperadaPctInput(e.target.value)}
                />
              </label>
            </div>

            <div className="three-col">
              <div className="kpi-subbox manual">
                <span className="kv-key">Economia anual (estimativa)</span>
                <p className="kpi-stat" style={{ fontSize: "30px" }}>
                  {formatarReais(estimativa.economiaAnualReais)}
                </p>
                <span className="small-note">
                  {formatarDecimalPtBr(estimativa.internacoesEvitadasAno)} internações evitadas/ano
                  (estimativa)
                </span>
              </div>

              <div className="kpi-subbox manual">
                <span className="kv-key">Custo anual do programa</span>
                <p className="kpi-stat" style={{ fontSize: "30px", color: "var(--color-text)" }}>
                  {formatarReais(estimativa.custoProgramaAnualReais)}
                </p>
                <span className="small-note">
                  {premissasAtuais.pacientes.toLocaleString("pt-BR")} pacientes ×{" "}
                  {formatarReais(premissasAtuais.mensalidadeReais)} × 12 meses
                </span>
              </div>

              <div
                className={`alert-box ${saldoNegativo ? "alert-error" : "alert-success"}`}
                style={{ justifyContent: "center", gap: "6px" }}
                data-testid="saldo-anual-estimativa"
              >
                <span className="kv-key" style={{ color: "inherit" }}>
                  Saldo anual (estimativa)
                </span>
                <strong style={{ fontSize: "30px", lineHeight: 1.1 }}>
                  {formatarReais(estimativa.saldoAnualReais)}
                </strong>
                <span className="small-note" style={{ color: "inherit" }}>
                  {saldoNegativo
                    ? "Custo anual supera a economia estimada"
                    : "Economia estimada cobre o custo anual"}
                </span>
              </div>
            </div>

            <div className="op-breakeven-grid">
              <div className="op-breakeven-item">
                <span className="kv-key">Internações para equilíbrio</span>
                <strong>
                  {estimativa.internacoesEquilibrioMes !== null &&
                  estimativa.internacoesEquilibrioAno !== null
                    ? `${formatarDecimalPtBr(estimativa.internacoesEquilibrioMes)}/mês (${formatarDecimalPtBr(estimativa.internacoesEquilibrioAno)}/ano)`
                    : "indefinido"}
                </strong>
              </div>
              <div className="op-breakeven-item">
                <span className="kv-key">Mensalidade de equilíbrio</span>
                <strong>
                  {estimativa.mensalidadeEquilibrioReais !== null
                    ? `${formatarReais(estimativa.mensalidadeEquilibrioReais)}/pac./mês`
                    : "indefinido"}
                </strong>
              </div>
              <div className="op-breakeven-item">
                <span className="kv-key">Redução esperada p/ equilíbrio</span>
                <strong>
                  {estimativa.reducaoEquilibrio !== null
                    ? `${formatarDecimalPtBr(estimativa.reducaoEquilibrio * 100)}%`
                    : "indefinido"}
                </strong>
              </div>
            </div>
          </section>

          <section className="card" aria-labelledby="sensibilidade-financeira-titulo">
            <div className="stack-sm" style={{ gap: "4px" }}>
              <h2 id="sensibilidade-financeira-titulo" className="card-title">
                Sensibilidade financeira por cenário
              </h2>
              <p className="card-subtitle">
                Recalculada em tempo real com as premissas acima, incluindo cenários desfavoráveis
                ao Contínuo.
              </p>
            </div>

            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Cenário</th>
                    <th>Adesão (M vs C)</th>
                    <th>Economia anual (est.)</th>
                    <th>Saldo anual (estimativa)</th>
                  </tr>
                </thead>
                <tbody>
                  {dados.sensibilidade.map((c) => {
                    const viab = calcularEstimativaViabilidade({
                      ...premissasAtuais,
                      pctAderentesContinuo: c.pctAderentesContinuo.media,
                      pctAderentesManual: c.pctAderentesManual.media,
                    });
                    const negativo = viab.saldoAnualReais < 0;
                    return (
                      <tr key={c.id}>
                        <td>
                          <div className="kv-stack" style={{ gap: "4px" }}>
                            <span className="kv-val-strong">{c.titulo}</span>
                            {c.desfavoravelAoContinuo && (
                              <span className="badge badge-warning" style={{ fontSize: "13px" }}>
                                Desfavorável ao Contínuo
                              </span>
                            )}
                          </div>
                        </td>
                        <td>
                          {formatarDecimalPtBr(c.pctAderentesManual.media)}% vs{" "}
                          <strong>{formatarDecimalPtBr(c.pctAderentesContinuo.media)}%</strong>
                        </td>
                        <td>{formatarReais(viab.economiaAnualReais)}</td>
                        <td>
                          <strong
                            style={{
                              color: negativo
                                ? "var(--color-danger-ink)"
                                : "var(--color-success-ink)",
                              whiteSpace: "nowrap",
                            }}
                          >
                            {formatarReais(viab.saldoAnualReais)}
                          </strong>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}

      {abaAtiva === "metodologia" && (
        <div
          id="panel-metodologia"
          role="tabpanel"
          aria-labelledby="tab-metodologia"
          className="stack-lg"
        >
          <section className="card">
            <div className="alert-box alert-info">
              <strong>Simulação com regra em código (não usa LLM).</strong>
              <span>{dados.metodoNota}</span>
            </div>

            <div className="op-method-stats">
              <div className="op-stock-cell">
                <span className="kv-key">Coorte fixa</span>
                <strong>{dados.populacaoSimulada} pacientes</strong>
              </div>
              <div className="op-stock-cell">
                <span className="kv-key">Repetições</span>
                <strong>{dados.quantidadeSeeds} seeds · {dados.horizonteDias} dias</strong>
              </div>
              <div className="op-stock-cell">
                <span className="kv-key">Compras médias (6m)</span>
                <strong>
                  C {formatarDecimalPtBr(dados.totalComprasContinuoMedia)} · M{" "}
                  {formatarDecimalPtBr(dados.totalComprasManualMedia)}
                </strong>
              </div>
              <div className="op-stock-cell">
                <span className="kv-key">Fricções (média/seed)</span>
                <strong>
                  {formatarDecimalPtBr(dados.revogacoesContinuoMedia)} rev. ·{" "}
                  {formatarDecimalPtBr(dados.desistenciasContinuoMedia)} des. ·{" "}
                  {formatarDecimalPtBr(dados.falhasEntregaContinuoMedia)} falhas
                </strong>
              </div>
            </div>
          </section>

          <section className="card" aria-labelledby="sensibilidade-titulo">
            <div className="stack-sm" style={{ gap: "4px" }}>
              <h2 id="sensibilidade-titulo" className="card-title">
                Análise de sensibilidade
              </h2>
              <p className="card-subtitle">
                Média e faixa (mín–máx) em {dados.quantidadeSeeds} seeds, gasto total por paciente
                e saldo anual estimado da operadora.
              </p>
            </div>

            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Cenário</th>
                    <th>Manual ≥ {dados.limiarAdesaoPercentual}%</th>
                    <th>Contínuo ≥ {dados.limiarAdesaoPercentual}%</th>
                    <th>Dias/mês (M vs C)</th>
                    <th>Gasto 6m/pac. (M vs C)</th>
                    <th>Saldo anual (estimativa)</th>
                  </tr>
                </thead>
                <tbody>
                  {dados.sensibilidade.map((c) => {
                    const viab = calcularEstimativaViabilidade({
                      ...premissasAtuais,
                      pctAderentesContinuo: c.pctAderentesContinuo.media,
                      pctAderentesManual: c.pctAderentesManual.media,
                    });
                    const negativo = viab.saldoAnualReais < 0;
                    return (
                      <tr key={c.id}>
                        <td>
                          <div className="kv-stack" style={{ gap: "4px" }}>
                            <span className="kv-val-strong">{c.titulo}</span>
                            <span className="small-note">{c.descricao}</span>
                            {c.desfavoravelAoContinuo && (
                              <span className="badge badge-warning" style={{ fontSize: "13px" }}>
                                Desfavorável ao Contínuo
                              </span>
                            )}
                          </div>
                        </td>
                        <td>
                          <strong>{formatarDecimalPtBr(c.pctAderentesManual.media)}%</strong>
                          <div className="small-note">
                            {formatarFaixaDecimal(c.pctAderentesManual)}%
                          </div>
                        </td>
                        <td>
                          <strong>{formatarDecimalPtBr(c.pctAderentesContinuo.media)}%</strong>
                          <div className="small-note">
                            {formatarFaixaDecimal(c.pctAderentesContinuo)}%
                          </div>
                        </td>
                        <td>
                          {formatarDecimalPtBr(c.diasSemRemedioManualMes.media)} vs{" "}
                          {formatarDecimalPtBr(c.diasSemRemedioContinuoMes.media)}
                        </td>
                        <td>
                          <div>{formatarMoeda(c.gastoTotalPacienteManualCentavos.media)}</div>
                          <div className="small-note">
                            vs {formatarMoeda(c.gastoTotalPacienteContinuoCentavos.media)}
                          </div>
                        </td>
                        <td>
                          <strong
                            style={{
                              color: negativo
                                ? "var(--color-danger-ink)"
                                : "var(--color-success-ink)",
                              whiteSpace: "nowrap",
                            }}
                          >
                            {formatarReais(viab.saldoAnualReais)}
                          </strong>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card" aria-labelledby="estoque-compras-titulo">
            <h2 id="estoque-compras-titulo" className="card-title">
              Compras e estoque sobrando ao fim dos 180 dias
            </h2>
            <div className="op-stock-strip">
              <div className="op-stock-cell">
                <span className="kv-key">Estoque inicial</span>
                <strong>{formatarDecimalPtBr(dados.estoqueInicialMedioComprimidos)} comp.</strong>
              </div>
              <div className="op-stock-cell">
                <span className="kv-key">Entregues (Contínuo)</span>
                <strong>+{formatarDecimalPtBr(dados.comprimidosEntreguesMedioContinuo)} comp.</strong>
              </div>
              <div className="op-stock-cell">
                <span className="kv-key">Consumidos (Contínuo)</span>
                <strong>−{formatarDecimalPtBr(dados.comprimidosConsumidosMedioContinuo)} comp.</strong>
              </div>
              <div className="op-stock-cell op-stock-highlight">
                <span className="kv-key">Em casa (dia 180)</span>
                <strong>
                  {formatarDecimalPtBr(dados.estoqueFinalMedioContinuoComprimidos)} comp.
                </strong>
              </div>
              <div className="op-stock-cell">
                <span className="kv-key">Pedidos em trânsito</span>
                <strong>{formatarDecimalPtBr(dados.pedidosEmTransitoFimContinuoMedia)} pedidos</strong>
              </div>
            </div>
            <p className="body-text" style={{ fontSize: "16px" }}>
              {dados.explicacaoCompras}
            </p>
          </section>

          <section className="card" aria-labelledby="limitacoes-titulo">
            <h2 id="limitacoes-titulo" className="card-title">
              Limitações da simulação
            </h2>
            <ul className="limitations-list">
              {dados.limitacoes.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </section>

          <details className="card details-card">
            <summary className="details-summary">Como a simulação foi feita</summary>
            <div className="details-body">
              <p className="body-text" style={{ fontSize: "16px" }}>
                {dados.metodoNota}
              </p>
              <p className="body-text" style={{ fontSize: "16px" }}>
                {dados.hipoteses.justificativaAbandono}
              </p>
              <p className="body-text" style={{ fontSize: "16px" }}>
                {dados.hipoteses.descricaoCompraPropria}
              </p>
              <div className="alert-box alert-info">
                <strong>Alteração transparente do cenário base</strong>
                <span>{dados.hipoteses.notaAlteracaoBase}</span>
              </div>
            </div>
          </details>
        </div>
      )}
    </AppShell>
  );
}
