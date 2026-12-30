interface KpiResumoCardProps {
  diasManual: number;
  diasContinuo: number;
  populacao: number;
}

/**
 * Componente isolado do KPI principal para facilitar evolução da fórmula
 * e da visualização sem impactar o restante do Painel da operadora.
 */
export function KpiResumoCard({
  diasManual,
  diasContinuo,
  populacao,
}: KpiResumoCardProps) {
  const colunas = 25;
  const totalPontos = Math.max(0, Math.round(diasManual));
  const linhas = Math.max(1, Math.ceil(totalPontos / colunas));
  const passo = 15;
  const raio = 5;
  const largura = colunas * passo;
  const altura = linhas * passo;

  return (
    <section className="card" aria-labelledby="kpi-principal-titulo">
      <h2
        id="kpi-principal-titulo"
        style={{
          fontSize: "32px",
          fontWeight: 700,
          lineHeight: 1.08,
          color: "var(--color-text)",
          margin: 0,
        }}
      >
        Dias sem remédio por mês, em {populacao} pacientes
      </h2>
      <p className="card-subtitle">Cada bolinha cheia representa um dia sem remédio.</p>

      <div className="kpi-compare-grid">
        <div className="kpi-subbox manual">
          <span className="kv-val-strong">Reposição manual</span>
          <p className="kpi-big" style={{ color: "var(--color-text-muted)" }}>
            {totalPontos}
          </p>
          <svg
            width={largura}
            height={altura}
            viewBox={`0 0 ${largura} ${altura}`}
            style={{ maxWidth: "100%", height: "auto" }}
            role="img"
            aria-label={`${totalPontos} dias sem remédio por mês na reposição manual`}
          >
            {Array.from({ length: totalPontos }).map((_, idx) => {
              const col = idx % colunas;
              const row = Math.floor(idx / colunas);
              return (
                <circle
                  key={idx}
                  cx={raio + 1 + col * passo}
                  cy={raio + 1 + row * passo}
                  r={raio}
                  fill="#64748B"
                />
              );
            })}
          </svg>
        </div>

        <div className="kpi-subbox continuo">
          <span className="kv-val-strong">Contínuo</span>
          <p className="kpi-big" style={{ color: "var(--color-primary)" }}>
            {diasContinuo < 1 ? "Menos de 1" : Math.round(diasContinuo)}
          </p>
          {diasContinuo < 1 && (
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <span
                aria-hidden="true"
                style={{
                  width: "12px",
                  height: "12px",
                  borderRadius: "999px",
                  border: "2px solid var(--color-primary)",
                  display: "inline-block",
                  flexShrink: 0,
                }}
              />
              <span className="small-note">A bolinha vazada indica menos de um dia.</span>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
