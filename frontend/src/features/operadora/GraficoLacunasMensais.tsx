import { formatarDecimalPtBr } from "../../domain/formatters";
import type { MesAgregado } from "../../domain/types";

interface GraficoLacunasMensaisProps {
  evolucao: MesAgregado[];
}

function barraTopoArredondado(x: number, y: number, w: number, h: number, r: number): string {
  if (h <= 0) return "";
  const raio = Math.min(r, w / 2, h);
  const base = y + h;
  return [
    `M ${x} ${base}`,
    `L ${x} ${y + raio}`,
    `Q ${x} ${y} ${x + raio} ${y}`,
    `L ${x + w - raio} ${y}`,
    `Q ${x + w} ${y} ${x + w} ${y + raio}`,
    `L ${x + w} ${base}`,
    "Z",
  ].join(" ");
}

/**
 * Gráfico SVG puro de barras verticais agrupadas com cantos superiores arredondados
 * comparando dias sem remédio por mês (Manual vs. Contínuo), usando cores de tokens.css.
 */
export function GraficoLacunasMensais({ evolucao }: GraficoLacunasMensaisProps) {
  const largura = 560;
  const altura = 270;
  const margemEsq = 26;
  const margemDir = 12;
  const margemTopo = 28;
  const margemBase = 34;

  const areaLargura = largura - margemEsq - margemDir;
  const areaAltura = altura - margemTopo - margemBase;
  const baselineY = margemTopo + areaAltura;

  const maiorValor = Math.max(
    1,
    ...evolucao.map((m) => Math.max(m.diasSemRemedioManual, m.diasSemRemedioContinuo)),
  );
  const topoEscala = Math.max(5, Math.ceil(maiorValor));
  const marcas = Array.from({ length: topoEscala + 1 }, (_, i) => i);

  const larguraGrupo = areaLargura / Math.max(1, evolucao.length);
  const larguraBarra = Math.min(32, larguraGrupo * 0.36);
  const espacoEntreBarras = 7;

  const resumoAcessivel = evolucao
    .map(
      (m) =>
        `${m.mes}: manual ${formatarDecimalPtBr(m.diasSemRemedioManual)}, contínuo ${formatarDecimalPtBr(m.diasSemRemedioContinuo)}`,
    )
    .join("; ");

  return (
    <div className="op-chart-wrap">
      <svg
        className="op-chart-svg"
        viewBox={`0 0 ${largura} ${altura}`}
        role="img"
        aria-label={`Dias sem remédio por mês. ${resumoAcessivel}.`}
      >
        {marcas.map((marca) => {
          const y = baselineY - (marca / topoEscala) * areaAltura;
          return (
            <g key={marca}>
              <line
                x1={margemEsq}
                x2={largura - margemDir}
                y1={y}
                y2={y}
                stroke={marca === 0 ? "#dce2ed" : "#eef2ff"}
                strokeWidth="1"
                strokeDasharray={marca === 0 ? undefined : "3 3"}
              />
              <text
                x={margemEsq - 9}
                y={y + 4}
                textAnchor="end"
                className="op-chart-axis-y"
              >
                {marca}
              </text>
            </g>
          );
        })}

        {evolucao.map((m, idx) => {
          const centroX = margemEsq + larguraGrupo * (idx + 0.5);
          const xManual = centroX - larguraBarra - espacoEntreBarras / 2;
          const xContinuo = centroX + espacoEntreBarras / 2;

          const hManual = Math.max(2, (m.diasSemRemedioManual / topoEscala) * areaAltura);
          const hContinuo = Math.max(4, (m.diasSemRemedioContinuo / topoEscala) * areaAltura);

          const yManual = baselineY - hManual;
          const yContinuo = baselineY - hContinuo;

          return (
            <g key={m.mes}>
              <title>
                {`${m.mes} — Manual: ${formatarDecimalPtBr(m.diasSemRemedioManual)} dias · Contínuo: ${formatarDecimalPtBr(m.diasSemRemedioContinuo)} dias`}
              </title>

              <path
                d={barraTopoArredondado(xManual, yManual, larguraBarra, hManual, 6)}
                fill="#64748b"
              />
              <text
                x={xManual + larguraBarra / 2}
                y={yManual - 8}
                textAnchor="middle"
                className="op-chart-val"
              >
                {formatarDecimalPtBr(m.diasSemRemedioManual)}
              </text>

              <path
                d={barraTopoArredondado(xContinuo, yContinuo, larguraBarra, hContinuo, 6)}
                fill="#0f766e"
              />
              <text
                x={xContinuo + larguraBarra / 2}
                y={yContinuo - 8}
                textAnchor="middle"
                className="op-chart-val op-chart-val-teal"
              >
                {formatarDecimalPtBr(m.diasSemRemedioContinuo)}
              </text>

              <text x={centroX} y={baselineY + 23} textAnchor="middle" className="op-chart-axis-x">
                {m.mes}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
