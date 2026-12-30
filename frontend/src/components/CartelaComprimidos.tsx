interface CartelaComprimidosProps {
  ativos: number;
  total?: number;
  variante: "hero" | "alerta" | "ok";
}

export function CartelaComprimidos({
  ativos,
  total = 30,
  variante,
}: CartelaComprimidosProps) {
  const colunas = 6;
  const linhas = Math.ceil(total / colunas);
  const raio = 9;
  const passo = 24;
  const largura = colunas * passo - (passo - raio * 2);
  const altura = linhas * passo - (passo - raio * 2);

  const corAtiva =
    variante === "hero"
      ? "#2DD4BF"
      : variante === "alerta"
        ? "#B45309"
        : "#0F766E";
  const corInativa = variante === "hero" ? "#5C5396" : "#DCE2ED";

  const preenchidos = Math.max(0, Math.min(total, ativos));

  return (
    <div
      className={`cartela-tray ${variante}`}
      role="img"
      aria-label={`${preenchidos} de ${total} comprimidos restantes`}
    >
      <svg width={largura} height={altura} viewBox={`0 0 ${largura} ${altura}`} fill="none">
        {Array.from({ length: total }).map((_, idx) => {
          const col = idx % colunas;
          const row = Math.floor(idx / colunas);
          return (
            <circle
              key={idx}
              cx={raio + col * passo}
              cy={raio + row * passo}
              r={raio}
              fill={idx < preenchidos ? corAtiva : corInativa}
            />
          );
        })}
      </svg>
    </div>
  );
}
