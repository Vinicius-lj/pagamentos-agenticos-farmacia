import { useCallback, useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { AppShell } from "../../components/AppShell";
import { LockIcon } from "../../components/Icons";
import { formatarDecimalPtBr, formatarMoeda } from "../../domain/formatters";
import { descreverRegiao } from "../../domain/privacidade";
import type { IndicadoresOperadora, MetricaFaixa } from "../../domain/types";
import { calcularEstimativaViabilidade } from "../../domain/viabilidade";
import { GraficoLacunasMensais } from "./GraficoLacunasMensais";
import { KpiResumoCard } from "./KpiResumoCard";

type AbaPainel = "geral" | "viabilidade" | "metodologia";
type PresetId = "privada" | "altoRisco" | "conservador";

interface PremissasInputs {
  pacientes: string;
  mensalidade: string;
  custoInternacao: string;
  taxaInternacaoPct: string;
  reducaoEsperadaPct: string;
}

const PRESET_OPERADORA_PRIVADA: PremissasInputs = {
  pacientes: "1000",
  mensalidade: "8",
  custoInternacao: "14000",
  taxaInternacaoPct: "15",
  reducaoEsperadaPct: "25",
};

const PRESET_ALTO_RISCO: PremissasInputs = {
  pacientes: "1000",
  mensalidade: "10",
  custoInternacao: "16000",
  taxaInternacaoPct: "22",
  reducaoEsperadaPct: "30",
};

const formatadorBrl = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
});

function formatarReais(valor: number, mostrarSinalPositivo = false): string {
  if (valor < 0) {
    return `-${formatadorBrl.format(Math.abs(valor))}`;
  }
  if (mostrarSinalPositivo && valor > 0) {
    return `+${formatadorBrl.format(valor)}`;
  }
  return formatadorBrl.format(valor);
}

function formatarPctUmaCasa(valor: number): string {
  return valor.toLocaleString("pt-BR", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  });
}

function formatarFaixaDecimal(faixa: MetricaFaixa): string {
  return `${formatarDecimalPtBr(faixa.minimo)}–${formatarDecimalPtBr(faixa.maximo)}`;
}

function lerNumero(texto: string, fallback: number): number {
  const normalizado = texto.replace(",", ".");
  const valor = Number.parseFloat(normalizado);
  return Number.isFinite(valor) && valor >= 0 ? valor : fallback;
}

function numeroParaInput(valor: string, fallback: number, max: number): number {
  const n = lerNumero(valor, fallback);
  return Math.min(max, Math.max(0, n));
}

export function PainelOperadoraPage() {
  const { store } = useAppServices();
  const [dados, setDados] = useState<IndicadoresOperadora | null>(null);
  const [erroCarga, setErroCarga] = useState<string | null>(null);
  const [abaAtiva, setAbaAtiva] = useState<AbaPainel>("geral");
  const [presetAtivo, setPresetAtivo] = useState<PresetId | null>("privada");

  const [pacientesInput, setPacientesInput] = useState(PRESET_OPERADORA_PRIVADA.pacientes);
  const [mensalidadeInput, setMensalidadeInput] = useState(PRESET_OPERADORA_PRIVADA.mensalidade);
  const [custoInternacaoInput, setCustoInternacaoInput] = useState(
    PRESET_OPERADORA_PRIVADA.custoInternacao,
  );
  const [taxaInternacaoPctInput, setTaxaInternacaoPctInput] = useState(
    PRESET_OPERADORA_PRIVADA.taxaInternacaoPct,
  );
  const [reducaoEsperadaPctInput, setReducaoEsperadaPctInput] = useState(
    PRESET_OPERADORA_PRIVADA.reducaoEsperadaPct,
  );

  const carregarIndicadores = useCallback(async () => {
    setErroCarga(null);
    try {
      const resposta = await store.operadora.obterIndicadores();
      setDados(resposta);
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

  const operadoraNav = (
    <nav className="header-nav" role="tablist" aria-label="Seções do painel da operadora">
      <button
        type="button"
        role="tab"
        id="tab-geral"
        aria-selected={abaAtiva === "geral"}
        aria-controls="panel-geral"
        className={`nav-item${abaAtiva === "geral" ? " active" : ""}`}
        onClick={() => setAbaAtiva("geral")}
      >
        Visão geral
      </button>
      <button
        type="button"
        role="tab"
        id="tab-viabilidade"
        aria-selected={abaAtiva === "viabilidade"}
        aria-controls="panel-viabilidade"
        className={`nav-item${abaAtiva === "viabilidade" ? " active" : ""}`}
        onClick={() => setAbaAtiva("viabilidade")}
      >
        Viabilidade
      </button>
      <button
        type="button"
        role="tab"
        id="tab-metodologia"
        aria-selected={abaAtiva === "metodologia"}
        aria-controls="panel-metodologia"
        className={`nav-item${abaAtiva === "metodologia" ? " active" : ""}`}
        onClick={() => setAbaAtiva("metodologia")}
      >
        Metodologia
      </button>
    </nav>
  );

  if (erroCarga) {
    return (
      <AppShell modo="operadora" operadoraNav={operadoraNav}>
        <div className="op-title-row">
          <h1 className="op-page-title">Painel da operadora</h1>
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
      <AppShell modo="operadora" operadoraNav={operadoraNav}>
        <p className="op-loading">Carregando indicadores…</p>
      </AppShell>
    );
  }

  const aplicarPreset = (id: PresetId) => {
    setPresetAtivo(id);
    if (id === "privada") {
      setPacientesInput(PRESET_OPERADORA_PRIVADA.pacientes);
      setMensalidadeInput(PRESET_OPERADORA_PRIVADA.mensalidade);
      setCustoInternacaoInput(PRESET_OPERADORA_PRIVADA.custoInternacao);
      setTaxaInternacaoPctInput(PRESET_OPERADORA_PRIVADA.taxaInternacaoPct);
      setReducaoEsperadaPctInput(PRESET_OPERADORA_PRIVADA.reducaoEsperadaPct);
      return;
    }
    if (id === "altoRisco") {
      setPacientesInput(PRESET_ALTO_RISCO.pacientes);
      setMensalidadeInput(PRESET_ALTO_RISCO.mensalidade);
      setCustoInternacaoInput(PRESET_ALTO_RISCO.custoInternacao);
      setTaxaInternacaoPctInput(PRESET_ALTO_RISCO.taxaInternacaoPct);
      setReducaoEsperadaPctInput(PRESET_ALTO_RISCO.reducaoEsperadaPct);
      return;
    }
    const p = dados.viabilidadePadrao.premissas;
    setPacientesInput(String(p.pacientes));
    setMensalidadeInput(String(p.mensalidadeReais));
    setCustoInternacaoInput(String(p.custoInternacaoReais));
    setTaxaInternacaoPctInput(String(p.taxaInternacaoAnual * 100));
    setReducaoEsperadaPctInput(String(p.reducaoEsperada * 100));
  };

  const premissasPadrao = dados.viabilidadePadrao.premissas;
  const premissasAtuais = {
    pacientes: lerNumero(pacientesInput, premissasPadrao.pacientes),
    mensalidadeReais: lerNumero(mensalidadeInput, premissasPadrao.mensalidadeReais),
    custoInternacaoReais: lerNumero(custoInternacaoInput, premissasPadrao.custoInternacaoReais),
    taxaInternacaoAnual:
      lerNumero(taxaInternacaoPctInput, premissasPadrao.taxaInternacaoAnual * 100) / 100,
    reducaoEsperada:
      lerNumero(reducaoEsperadaPctInput, premissasPadrao.reducaoEsperada * 100) / 100,
  };

  const estimativa = calcularEstimativaViabilidade({
    ...premissasAtuais,
    pctAderentesContinuo: dados.pctAderentesContinuo.media,
    pctAderentesManual: dados.pctAderentesManual.media,
  });

  const saldoNegativo = estimativa.saldoAnualReais < 0;
  const tetoBarraFinanceira = Math.max(
    1,
    estimativa.economiaAnualReais,
    estimativa.custoProgramaAnualReais,
  );
  const larguraEconomia = Math.round((estimativa.economiaAnualReais / tetoBarraFinanceira) * 100);
  const larguraCusto = Math.round((estimativa.custoProgramaAnualReais / tetoBarraFinanceira) * 100);

  return (
    <AppShell modo="operadora" operadoraNav={operadoraNav}>
      <div className="op-title-row">
        <h1 className="op-page-title">Painel da operadora</h1>
        <span className="op-period-text">Últimos 6 meses</span>
      </div>

      {abaAtiva === "geral" && (
        <div id="panel-geral" role="tabpanel" aria-labelledby="tab-geral" className="op-stack">
          <KpiResumoCard
            pctManual={dados.pctAderentesManual}
            pctContinuo={dados.pctAderentesContinuo}
            diasManual={dados.diasSemRemedioManualMes}
            diasContinuo={dados.diasSemRemedioContinuoMes}
            gastoTotalManualCentavos={dados.gastoTotalPacienteManualCentavos}
            gastoTotalContinuoCentavos={dados.gastoTotalPacienteContinuoCentavos}
            gastoCompraManualCentavos={dados.gastoMedioManualCentavos}
            gastoCompraContinuoCentavos={dados.gastoMedioContinuoCentavos}
            saldoAnualReais={estimativa.saldoAnualReais}
            pacientesSimulacao={premissasAtuais.pacientes}
            mensalidadeReais={premissasAtuais.mensalidadeReais}
            limiarPercentual={dados.limiarAdesaoPercentual}
            quantidadeSeeds={dados.quantidadeSeeds}
            onSimular={() => setAbaAtiva("viabilidade")}
          />

          <div className="op-bento-grid">
            <section className="op-card" aria-labelledby="mes-a-mes-titulo">
              <div className="op-card-head">
                <div>
                  <h2 id="mes-a-mes-titulo" className="op-card-title">
                    Lacunas mensais (dias sem remédio)
                  </h2>
                  <p className="op-card-sub">Média mensal por beneficiário</p>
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

              <GraficoLacunasMensais evolucao={dados.evolucaoMensal} />
            </section>

            <section className="op-card" aria-labelledby="por-regiao-titulo">
              <div className="op-card-head">
                <div>
                  <h2 id="por-regiao-titulo" className="op-card-title">
                    Cobertura por regional
                  </h2>
                  <p className="op-card-sub">
                    Remédio em ≥ {dados.limiarAdesaoPercentual}% dos dias (Contínuo vs. manual)
                  </p>
                </div>
                <span className="op-lgpd-badge">
                  <LockIcon size={12} />
                  <span>LGPD</span>
                </span>
              </div>

              <div className="op-region-list">
                {dados.regioes.map((item) => {
                  const r = descreverRegiao(item);
                  if (r.oculta) {
                    return (
                      <div key={r.regiao} className="op-region-row is-hidden">
                        <span className="op-region-name">{r.regiao}</span>
                        <span className="op-region-hidden-msg">
                          <LockIcon size={13} />
                          <span>{r.mensagem}</span>
                        </span>
                      </div>
                    );
                  }
                  return (
                    <div
                      key={r.regiao}
                      className="op-region-item"
                      title={`Contínuo ${formatarDecimalPtBr(r.pctAderentesContinuo)}% (${formatarDecimalPtBr(r.diasSemRemedioContinuoMes)} d/m) · Manual ${formatarDecimalPtBr(r.pctAderentesManual)}% (${formatarDecimalPtBr(r.diasSemRemedioManualMes)} d/m)`}
                    >
                      <div className="op-region-top-line">
                        <span className="op-region-name">
                          {r.regiao}{" "}
                          <span className="op-region-count">({r.pacientes} pac.)</span>
                        </span>
                        <span className="op-region-scores">
                          <strong className="op-region-pct-teal">
                            {formatarPctUmaCasa(r.pctAderentesContinuo)}%
                          </strong>
                          <span className="op-region-pct-manual">
                            vs {formatarPctUmaCasa(r.pctAderentesManual)}% manual
                          </span>
                        </span>
                      </div>
                      <div className="op-region-bars" aria-hidden="true">
                        <div className="op-region-track">
                          <div
                            className="op-region-fill"
                            style={{
                              width: `${Math.min(100, Math.max(0, r.pctAderentesContinuo))}%`,
                            }}
                          />
                        </div>
                        <div className="op-region-track op-region-track-sm">
                          <div
                            className="op-region-fill-manual"
                            style={{
                              width: `${Math.min(100, Math.max(0, r.pctAderentesManual))}%`,
                            }}
                          />
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          </div>
        </div>
      )}

      {abaAtiva === "viabilidade" && (
        <div
          id="panel-viabilidade"
          role="tabpanel"
          aria-labelledby="tab-viabilidade"
          className="op-stack"
        >
          <div className="op-viab-top">
            <div>
              <h2 className="op-card-title">Economia potencial e ponto de equilíbrio</h2>
              <p className="op-card-sub">
                Premissas editáveis em tempo real. Todos os valores financeiros são estimativas.
              </p>
            </div>
            <div className="op-preset-group" role="group" aria-label="Cenários de premissas">
              <button
                type="button"
                className={`op-preset-btn${presetAtivo === "privada" ? " active" : ""}`}
                onClick={() => aplicarPreset("privada")}
              >
                Operadora privada
              </button>
              <button
                type="button"
                className={`op-preset-btn${presetAtivo === "altoRisco" ? " active" : ""}`}
                onClick={() => aplicarPreset("altoRisco")}
              >
                Alto risco crônico
              </button>
              <button
                type="button"
                className={`op-preset-btn${presetAtivo === "conservador" ? " active" : ""}`}
                onClick={() => aplicarPreset("conservador")}
              >
                Cenário negativo
              </button>
            </div>
          </div>

          <div className="op-viab-grid">
            <section className="op-card" aria-label="Premissas do cálculo">
              <h3 className="op-section-kicker">Premissas da carteira</h3>

              <div className="op-slider-list">
                <div className="op-slider-item">
                  <div className="op-slider-head">
                    <label htmlFor="inp-pacientes" className="op-slider-label">
                      Pacientes ativos
                    </label>
                    <input
                      id="inp-pacientes"
                      type="number"
                      min="1"
                      step="10"
                      className="op-num-input"
                      value={pacientesInput}
                      onChange={(e) => {
                        setPresetAtivo(null);
                        setPacientesInput(e.target.value);
                      }}
                    />
                  </div>
                  <input
                    type="range"
                    min="100"
                    max="5000"
                    step="50"
                    aria-label="Controle deslizante de pacientes ativos"
                    className="op-range"
                    value={numeroParaInput(pacientesInput, premissasPadrao.pacientes, 5000)}
                    onChange={(e) => {
                      setPresetAtivo(null);
                      setPacientesInput(e.target.value);
                    }}
                  />
                </div>

                <div className="op-slider-item">
                  <div className="op-slider-head">
                    <label htmlFor="inp-mensalidade" className="op-slider-label">
                      Mensalidade (R$/mês)
                    </label>
                    <input
                      id="inp-mensalidade"
                      type="number"
                      min="0"
                      step="1"
                      className="op-num-input"
                      value={mensalidadeInput}
                      onChange={(e) => {
                        setPresetAtivo(null);
                        setMensalidadeInput(e.target.value);
                      }}
                    />
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="30"
                    step="1"
                    aria-label="Controle deslizante de mensalidade"
                    className="op-range"
                    value={numeroParaInput(mensalidadeInput, premissasPadrao.mensalidadeReais, 30)}
                    onChange={(e) => {
                      setPresetAtivo(null);
                      setMensalidadeInput(e.target.value);
                    }}
                  />
                </div>

                <div className="op-slider-item">
                  <div className="op-slider-head">
                    <label htmlFor="inp-custo-int" className="op-slider-label">
                      Custo de internação (R$)
                    </label>
                    <input
                      id="inp-custo-int"
                      type="number"
                      min="0"
                      step="500"
                      className="op-num-input"
                      value={custoInternacaoInput}
                      onChange={(e) => {
                        setPresetAtivo(null);
                        setCustoInternacaoInput(e.target.value);
                      }}
                    />
                  </div>
                  <input
                    type="range"
                    min="4000"
                    max="30000"
                    step="500"
                    aria-label="Controle deslizante de custo de internação"
                    className="op-range"
                    value={numeroParaInput(
                      custoInternacaoInput,
                      premissasPadrao.custoInternacaoReais,
                      30000,
                    )}
                    onChange={(e) => {
                      setPresetAtivo(null);
                      setCustoInternacaoInput(e.target.value);
                    }}
                  />
                </div>

                <div className="op-slider-item">
                  <div className="op-slider-head">
                    <label htmlFor="inp-taxa-int" className="op-slider-label">
                      Taxa anual de internação (%)
                    </label>
                    <input
                      id="inp-taxa-int"
                      type="number"
                      min="0"
                      max="100"
                      step="1"
                      className="op-num-input"
                      value={taxaInternacaoPctInput}
                      onChange={(e) => {
                        setPresetAtivo(null);
                        setTaxaInternacaoPctInput(e.target.value);
                      }}
                    />
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="40"
                    step="1"
                    aria-label="Controle deslizante de taxa anual de internação"
                    className="op-range"
                    value={numeroParaInput(
                      taxaInternacaoPctInput,
                      premissasPadrao.taxaInternacaoAnual * 100,
                      40,
                    )}
                    onChange={(e) => {
                      setPresetAtivo(null);
                      setTaxaInternacaoPctInput(e.target.value);
                    }}
                  />
                </div>

                <div className="op-slider-item">
                  <div className="op-slider-head">
                    <label htmlFor="inp-reducao" className="op-slider-label">
                      Redução esperada (%)
                    </label>
                    <input
                      id="inp-reducao"
                      type="number"
                      min="0"
                      max="100"
                      step="1"
                      className="op-num-input"
                      value={reducaoEsperadaPctInput}
                      onChange={(e) => {
                        setPresetAtivo(null);
                        setReducaoEsperadaPctInput(e.target.value);
                      }}
                    />
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="60"
                    step="1"
                    aria-label="Controle deslizante de redução esperada"
                    className="op-range"
                    value={numeroParaInput(
                      reducaoEsperadaPctInput,
                      premissasPadrao.reducaoEsperada * 100,
                      60,
                    )}
                    onChange={(e) => {
                      setPresetAtivo(null);
                      setReducaoEsperadaPctInput(e.target.value);
                    }}
                  />
                </div>
              </div>
            </section>

            <div className="op-stack">
              <section
                className={`op-card op-saldo-card${saldoNegativo ? " is-negative" : " is-positive"}`}
                data-testid="saldo-anual-estimativa"
              >
                <div className="op-card-head">
                  <span className="op-saldo-label">Saldo anual (estimativa)</span>
                  <span className={`op-status-chip${saldoNegativo ? " danger" : " success"}`}>
                    {saldoNegativo ? "Abaixo do equilíbrio" : "Acima do equilíbrio"}
                  </span>
                </div>

                <p className="op-saldo-big">
                  {formatarReais(estimativa.saldoAnualReais, true)}
                </p>

                <p className="op-card-sub">
                  {formatarDecimalPtBr(estimativa.internacoesEvitadasAno)} internações evitadas/ano
                  (estimativa) ·{" "}
                  {premissasAtuais.pacientes.toLocaleString("pt-BR")} pacientes ×{" "}
                  {formatarReais(premissasAtuais.mensalidadeReais)}/mês
                </p>

                <div className="op-fin-bars">
                  <div className="op-fin-bar-row">
                    <div className="op-fin-bar-meta">
                      <span>Economia anual estimada</span>
                      <strong>{formatarReais(estimativa.economiaAnualReais)}</strong>
                    </div>
                    <div className="op-region-track">
                      <div
                        className="op-region-fill"
                        style={{ width: `${larguraEconomia}%` }}
                      />
                    </div>
                  </div>
                  <div className="op-fin-bar-row">
                    <div className="op-fin-bar-meta">
                      <span>Custo anual do programa</span>
                      <strong>{formatarReais(estimativa.custoProgramaAnualReais)}</strong>
                    </div>
                    <div className="op-region-track">
                      <div
                        className="op-fin-fill-cost"
                        style={{ width: `${larguraCusto}%` }}
                      />
                    </div>
                  </div>
                </div>
              </section>

              <div className="op-breakeven-grid">
                <div className="op-be-card">
                  <span className="op-be-label">Internações p/ equilíbrio</span>
                  <strong className="op-be-val">
                    {estimativa.internacoesEquilibrioMes !== null &&
                    estimativa.internacoesEquilibrioAno !== null
                      ? `${formatarDecimalPtBr(estimativa.internacoesEquilibrioMes)}/mês`
                      : "indefinido"}
                  </strong>
                  {estimativa.internacoesEquilibrioAno !== null && (
                    <span className="op-be-sub">
                      {formatarDecimalPtBr(estimativa.internacoesEquilibrioAno)}/ano
                    </span>
                  )}
                </div>

                <div className="op-be-card">
                  <span className="op-be-label">Mensalidade de equilíbrio</span>
                  <strong className="op-be-val">
                    {estimativa.mensalidadeEquilibrioReais !== null
                      ? formatarReais(estimativa.mensalidadeEquilibrioReais)
                      : "indefinido"}
                  </strong>
                  <span className="op-be-sub">por paciente/mês</span>
                </div>

                <div className="op-be-card">
                  <span className="op-be-label">Redução p/ equilíbrio</span>
                  <strong className="op-be-val">
                    {estimativa.reducaoEquilibrio !== null
                      ? `${formatarDecimalPtBr(estimativa.reducaoEquilibrio * 100)}%`
                      : "indefinido"}
                  </strong>
                  <span className="op-be-sub">queda em internações</span>
                </div>
              </div>
            </div>
          </div>

          <section className="op-card" aria-labelledby="sensibilidade-financeira-titulo">
            <div className="op-card-head">
              <div>
                <h2 id="sensibilidade-financeira-titulo" className="op-card-title">
                  Sensibilidade financeira por cenário
                </h2>
                <p className="op-card-sub">
                  Recalculada ao vivo com as premissas acima, incluindo cenários desfavoráveis ao
                  Contínuo.
                </p>
              </div>
            </div>

            <div className="table-scroll">
              <table className="op-table">
                <thead>
                  <tr>
                    <th>Cenário</th>
                    <th>Adesão (M vs C)</th>
                    <th className="op-num-col">Economia anual (est.)</th>
                    <th className="op-num-col">Saldo anual (estimativa)</th>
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
                          <div className="op-cell-stack">
                            <span className="op-cell-strong">{c.titulo}</span>
                            {c.desfavoravelAoContinuo && (
                              <span className="op-chip-warn">Desfavorável ao Contínuo</span>
                            )}
                          </div>
                        </td>
                        <td>
                          {formatarDecimalPtBr(c.pctAderentesManual.media)}% vs{" "}
                          <strong>{formatarDecimalPtBr(c.pctAderentesContinuo.media)}%</strong>
                        </td>
                        <td className="op-num-col">{formatarReais(viab.economiaAnualReais)}</td>
                        <td className="op-num-col">
                          <strong className={negativo ? "op-txt-danger" : "op-txt-success"}>
                            {formatarReais(viab.saldoAnualReais, true)}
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
          className="op-stack"
        >
          <section className="op-card">
            <div className="op-method-banner">
              <strong>Simulação com regra em código (não usa LLM).</strong>
              <span>{dados.metodoNota}</span>
            </div>

            <div className="op-stat-strip">
              <div className="op-stat-tile">
                <span className="op-be-label">Coorte fixa</span>
                <strong>{dados.populacaoSimulada} pacientes</strong>
              </div>
              <div className="op-stat-tile">
                <span className="op-be-label">Repetições</span>
                <strong>
                  {dados.quantidadeSeeds} seeds · {dados.horizonteDias} dias
                </strong>
              </div>
              <div className="op-stat-tile">
                <span className="op-be-label">Compras médias (6m)</span>
                <strong>
                  C {formatarDecimalPtBr(dados.totalComprasContinuoMedia)} · M{" "}
                  {formatarDecimalPtBr(dados.totalComprasManualMedia)}
                </strong>
              </div>
              <div className="op-stat-tile">
                <span className="op-be-label">Fricções (média/seed)</span>
                <strong>
                  {formatarDecimalPtBr(dados.revogacoesContinuoMedia)} rev. ·{" "}
                  {formatarDecimalPtBr(dados.desistenciasContinuoMedia)} des. ·{" "}
                  {formatarDecimalPtBr(dados.falhasEntregaContinuoMedia)} falhas
                </strong>
              </div>
            </div>
          </section>

          <section className="op-card" aria-labelledby="sensibilidade-titulo">
            <div className="op-card-head">
              <div>
                <h2 id="sensibilidade-titulo" className="op-card-title">
                  Análise de sensibilidade
                </h2>
                <p className="op-card-sub">
                  Média e faixa (mín–máx) em {dados.quantidadeSeeds} seeds, gasto total por paciente
                  e saldo anual estimado.
                </p>
              </div>
            </div>

            <div className="table-scroll">
              <table className="op-table">
                <thead>
                  <tr>
                    <th>Cenário</th>
                    <th>Manual ≥ {dados.limiarAdesaoPercentual}%</th>
                    <th>Contínuo ≥ {dados.limiarAdesaoPercentual}%</th>
                    <th>Dias/mês (M vs C)</th>
                    <th>Gasto 6m/pac. (M vs C)</th>
                    <th className="op-num-col">Saldo anual (est.)</th>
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
                          <div className="op-cell-stack">
                            <span className="op-cell-strong">{c.titulo}</span>
                            <span className="op-cell-sub">{c.descricao}</span>
                            {c.desfavoravelAoContinuo && (
                              <span className="op-chip-warn">Desfavorável ao Contínuo</span>
                            )}
                          </div>
                        </td>
                        <td>
                          <strong>{formatarDecimalPtBr(c.pctAderentesManual.media)}%</strong>
                          <div className="op-cell-sub">
                            {formatarFaixaDecimal(c.pctAderentesManual)}%
                          </div>
                        </td>
                        <td>
                          <strong>{formatarDecimalPtBr(c.pctAderentesContinuo.media)}%</strong>
                          <div className="op-cell-sub">
                            {formatarFaixaDecimal(c.pctAderentesContinuo)}%
                          </div>
                        </td>
                        <td>
                          {formatarDecimalPtBr(c.diasSemRemedioManualMes.media)} vs{" "}
                          {formatarDecimalPtBr(c.diasSemRemedioContinuoMes.media)}
                        </td>
                        <td>
                          <div>{formatarMoeda(c.gastoTotalPacienteManualCentavos.media)}</div>
                          <div className="op-cell-sub">
                            vs {formatarMoeda(c.gastoTotalPacienteContinuoCentavos.media)}
                          </div>
                        </td>
                        <td className="op-num-col">
                          <strong className={negativo ? "op-txt-danger" : "op-txt-success"}>
                            {formatarReais(viab.saldoAnualReais, true)}
                          </strong>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <div className="op-method-bottom-grid">
            <section className="op-card" aria-labelledby="estoque-compras-titulo">
              <h2 id="estoque-compras-titulo" className="op-card-title">
                Compras e estoque sobrando ao fim dos 180 dias
              </h2>
              <div className="op-stock-strip">
                <div className="op-stat-tile">
                  <span className="op-be-label">Estoque inicial</span>
                  <strong>{formatarDecimalPtBr(dados.estoqueInicialMedioComprimidos)} comp.</strong>
                </div>
                <div className="op-stat-tile">
                  <span className="op-be-label">Entregues (C)</span>
                  <strong>
                    +{formatarDecimalPtBr(dados.comprimidosEntreguesMedioContinuo)} comp.
                  </strong>
                </div>
                <div className="op-stat-tile">
                  <span className="op-be-label">Consumidos (C)</span>
                  <strong>
                    −{formatarDecimalPtBr(dados.comprimidosConsumidosMedioContinuo)} comp.
                  </strong>
                </div>
                <div className="op-stat-tile is-accent">
                  <span className="op-be-label">Em casa (d180)</span>
                  <strong>
                    {formatarDecimalPtBr(dados.estoqueFinalMedioContinuoComprimidos)} comp.
                  </strong>
                </div>
                <div className="op-stat-tile">
                  <span className="op-be-label">Em trânsito</span>
                  <strong>
                    {formatarDecimalPtBr(dados.pedidosEmTransitoFimContinuoMedia)} pedidos
                  </strong>
                </div>
              </div>
              <p className="op-body-note">{dados.explicacaoCompras}</p>
            </section>

            <section className="op-card" aria-labelledby="limitacoes-titulo">
              <h2 id="limitacoes-titulo" className="op-card-title">
                Limitações da simulação
              </h2>
              <ul className="op-limitations-list">
                {dados.limitacoes.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </section>
          </div>

          <details className="op-card op-details-card">
            <summary className="op-details-summary">Como a simulação foi feita</summary>
            <div className="op-details-body">
              <p className="op-body-note">{dados.metodoNota}</p>
              <p className="op-body-note">{dados.hipoteses.justificativaAbandono}</p>
              <p className="op-body-note">{dados.hipoteses.descricaoCompraPropria}</p>
              <div className="op-method-banner">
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
