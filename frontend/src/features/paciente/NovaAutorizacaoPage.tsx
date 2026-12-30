import { type FormEvent, useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { Link, useRouter } from "../../app/router";
import { AppShell } from "../../components/AppShell";
import { LockIcon } from "../../components/Icons";
import { formatarMoeda, parseValorReaisParaCentavos } from "../../domain/formatters";
import type { FarmaciaCatalogo, ProdutoCatalogo } from "../../domain/types";
import { ErroCodigoMfa } from "../../services/api";

export function NovaAutorizacaoPage() {
  const { store } = useAppServices();
  const { navigate } = useRouter();

  const [produtos, setProdutos] = useState<ProdutoCatalogo[]>([]);
  const [farmacias, setFarmacias] = useState<FarmaciaCatalogo[]>([]);

  const [etapa, setEtapa] = useState<"formulario" | "revisao">("formulario");
  const [sku, setSku] = useState("losartana-50mg-30cp-lab-a");
  const [aceitaGenerico, setAceitaGenerico] = useState(true);
  const [farmaciaIds, setFarmaciaIds] = useState<string[]>(["farmacia-alfa", "farmacia-beta"]);
  const [consumoDiario, setConsumoDiario] = useState("1");
  const [comprimidosEmCasa, setComprimidosEmCasa] = useState("16");
  const [limiteCompra, setLimiteCompra] = useState("R$ 45,00");
  const [limiteTotal, setLimiteTotal] = useState("R$ 540,00");
  const [maxCompras, setMaxCompras] = useState("12");
  const [validade, setValidade] = useState("18 de junho do próximo ano");
  const [preferencia, setPreferencia] = useState("Ex.: prefiro entrega à tarde");

  const [codigo, setCodigo] = useState("123456");
  const [erroCodigo, setErroCodigo] = useState(false);

  useEffect(() => {
    void Promise.all([
      store.paciente.listarProdutos(),
      store.paciente.listarFarmacias(),
    ]).then(([prods, farms]) => {
      setProdutos(prods);
      setFarmacias(farms);
    });
  }, [store]);

  const produtoSelecionado = produtos.find((p) => p.sku === sku);
  const maxPorCompraCentavos = parseValorReaisParaCentavos(limiteCompra) || 4500;
  const maxTotalCentavos = parseValorReaisParaCentavos(limiteTotal) || 54000;
  const maxComprasNum = Math.max(1, Number.parseInt(maxCompras, 10) || 12);
  const consumoNum = Math.max(1, Number.parseInt(consumoDiario, 10) || 1);
  const estoqueNum = Math.max(0, Number.parseInt(comprimidosEmCasa, 10) || 16);

  const toggleFarmacia = (id: string) => {
    setFarmaciaIds((atual) => {
      if (atual.includes(id)) {
        return atual.length > 1 ? atual.filter((f) => f !== id) : atual;
      }
      return [...atual, id];
    });
  };

  const assinar = async (codigoParaUsar: string) => {
    setErroCodigo(false);
    try {
      await store.paciente.criarAutorizacao(
        {
          sku,
          aceitaGenerico,
          farmaciaIds,
          consumoDiario: consumoNum,
          comprimidosEmCasa: estoqueNum,
          maxPorCompraCentavos,
          maxTotalCentavos,
          maxCompras: maxComprasNum,
          validoAteTexto: validade,
          preferencia,
        },
        codigoParaUsar,
      );
      navigate("/paciente");
    } catch (erro) {
      if (erro instanceof ErroCodigoMfa) {
        setCodigo(codigoParaUsar);
        setErroCodigo(true);
      }
    }
  };

  const handleRevisar = (e: FormEvent) => {
    e.preventDefault();
    if (produtoSelecionado?.retencaoReceita) return;
    setEtapa("revisao");
  };

  const handleAssinarSubmit = (e: FormEvent) => {
    e.preventDefault();
    void assinar(codigo);
  };

  if (etapa === "revisao") {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">ETAPA 2 DE 2 / AUTORIZAÇÃO</p>
          <h1 className="page-title">Revisão e assinatura</h1>
          <p className="page-subtitle">
            Confira suas regras antes de permitir compras automáticas.
          </p>
        </div>

        <div className="two-col">
          <section className="card">
            <h2 className="card-title">Regras da autorização</h2>
            <div className="kv-list">
              <div className="kv-stack">
                <span className="kv-key">Medicamento</span>
                <span className="kv-val">
                  {produtoSelecionado?.titulo ?? "Medicamento de demonstração"}
                </span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Genérico</span>
                <span className="kv-val">
                  {aceitaGenerico ? "Sim, aceito genérico" : "Somente referência"}
                </span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Farmácias autorizadas</span>
                <span className="kv-val">
                  {farmacias
                    .filter((f) => farmaciaIds.includes(f.farmaciaId))
                    .map((f) => f.nome)
                    .join(" e ")}
                </span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Uso e estoque inicial</span>
                <span className="kv-val">
                  {consumoNum} comprimido por dia · {estoqueNum} em casa
                </span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Limite por compra</span>
                <span className="kv-val">{formatarMoeda(maxPorCompraCentavos)}, com frete</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Limite total</span>
                <span className="kv-val">{formatarMoeda(maxTotalCentavos)}</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Máximo de compras</span>
                <span className="kv-val">{maxComprasNum} compras</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Intervalo mínimo</span>
                <span className="kv-val">25 dias entre compras</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Validade</span>
                <span className="kv-val">Até {validade}</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Preferência de entrega</span>
                <span className="kv-val">{preferencia || "Nenhuma"}</span>
              </div>
            </div>
          </section>

          <section className="card">
            <span className="badge badge-info">
              <LockIcon size={16} />
              <span>Assinatura de demonstração</span>
            </span>
            <h2 className="card-title">Assinar com um código</h2>
            <p className="body-text">
              Compras fora das regras precisam da sua aprovação. Você pode desligar a reposição
              quando quiser.
            </p>

            <form className="stack-sm" onSubmit={handleAssinarSubmit} style={{ gap: "14px" }}>
              <div className="field">
                <label className="field-label" htmlFor="assinar-codigo">
                  Código de 6 números
                </label>
                <input
                  id="assinar-codigo"
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  className="field-input"
                  value={codigo}
                  onChange={(e) => {
                    setCodigo(e.target.value);
                    setErroCodigo(false);
                  }}
                  required
                />
              </div>

              {erroCodigo && (
                <div className="alert-box alert-error" role="alert">
                  <strong>Código incorreto</strong>
                  <span>Nada foi assinado. Use 123456 para tentar de novo.</span>
                </div>
              )}

              {erroCodigo ? (
                <button
                  type="button"
                  className="btn btn-primary btn-full"
                  onClick={() => {
                    setCodigo("123456");
                    void assinar("123456");
                  }}
                >
                  Usar 123456 e assinar
                </button>
              ) : (
                <>
                  <button type="submit" className="btn btn-primary btn-full">
                    Assinar autorização
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-full"
                    onClick={() => void assinar("000000")}
                  >
                    Testar código 000000
                  </button>
                </>
              )}

              <button
                type="button"
                className="btn btn-secondary btn-full"
                onClick={() => {
                  setEtapa("formulario");
                  setErroCodigo(false);
                }}
              >
                Editar regras
              </button>
            </form>
          </section>
        </div>
      </AppShell>
    );
  }

  return (
    <AppShell modo="paciente">
      <div className="page-header">
        <p className="eyebrow">ETAPA 1 DE 2 / AUTORIZAÇÃO</p>
        <h1 className="page-title">Nova autorização</h1>
        <p className="page-subtitle">
          Defina as regras de compra. Estes são dados preenchidos para a demonstração.
        </p>
      </div>

      <form className="two-col" onSubmit={handleRevisar}>
        <section className="card">
          <h2 className="card-title">Medicamento e estoque</h2>

          <div className="field">
            <label className="field-label" htmlFor="nova-medicamento">
              Medicamento
            </label>
            <select
              id="nova-medicamento"
              className="field-select"
              value={sku}
              onChange={(e) => setSku(e.target.value)}
            >
              {produtos.map((p) => (
                <option key={p.sku} value={p.sku} disabled={p.retencaoReceita}>
                  {p.retencaoReceita
                    ? `${p.titulo} — Bloqueado: exige retenção de receita`
                    : p.titulo}
                </option>
              ))}
            </select>
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={aceitaGenerico}
              onChange={(e) => setAceitaGenerico(e.target.checked)}
            />
            <span>Sim, aceito genérico equivalente</span>
          </label>

          <fieldset style={{ border: "none", padding: 0, margin: 0 }} className="stack-sm">
            <legend className="field-label" style={{ marginBottom: "6px" }}>
              Farmácias autorizadas
            </legend>
            {farmacias.map((f) => (
              <label key={f.farmaciaId} className="checkbox-row">
                <input
                  type="checkbox"
                  checked={farmaciaIds.includes(f.farmaciaId)}
                  onChange={() => toggleFarmacia(f.farmaciaId)}
                />
                <span>{f.nome}</span>
              </label>
            ))}
          </fieldset>

          <div className="field-grid-2">
            <div className="field">
              <label className="field-label" htmlFor="nova-consumo">
                Comprimidos por dia
              </label>
              <input
                id="nova-consumo"
                type="number"
                min={1}
                className="field-input"
                value={consumoDiario}
                onChange={(e) => setConsumoDiario(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label className="field-label" htmlFor="nova-estoque">
                Comprimidos em casa
              </label>
              <input
                id="nova-estoque"
                type="number"
                min={0}
                className="field-input"
                value={comprimidosEmCasa}
                onChange={(e) => setComprimidosEmCasa(e.target.value)}
                required
              />
            </div>
          </div>
        </section>

        <section className="card">
          <h2 className="card-title">Limites da reposição</h2>

          <div className="field">
            <label className="field-label" htmlFor="nova-limite-compra">
              Limite por compra, com frete
            </label>
            <input
              id="nova-limite-compra"
              type="text"
              className="field-input"
              value={limiteCompra}
              onChange={(e) => setLimiteCompra(e.target.value)}
              required
            />
          </div>

          <div className="field">
            <label className="field-label" htmlFor="nova-limite-total">
              Limite total
            </label>
            <input
              id="nova-limite-total"
              type="text"
              className="field-input"
              value={limiteTotal}
              onChange={(e) => setLimiteTotal(e.target.value)}
              required
            />
          </div>

          <div className="field">
            <label className="field-label" htmlFor="nova-max-compras">
              Máximo de compras
            </label>
            <input
              id="nova-max-compras"
              type="number"
              min={1}
              max={12}
              className="field-input"
              value={maxCompras}
              onChange={(e) => setMaxCompras(e.target.value)}
              required
            />
          </div>

          <div className="field">
            <label className="field-label" htmlFor="nova-validade">
              Validade
            </label>
            <input
              id="nova-validade"
              type="text"
              className="field-input"
              value={validade}
              onChange={(e) => setValidade(e.target.value)}
              required
            />
          </div>

          <div className="field">
            <label className="field-label" htmlFor="nova-preferencia">
              Preferência de entrega
            </label>
            <input
              id="nova-preferencia"
              type="text"
              className="field-input"
              value={preferencia}
              onChange={(e) => setPreferencia(e.target.value)}
            />
            <span className="small-note">A preferência não aumenta seus limites.</span>
          </div>

          <button type="submit" className="btn btn-primary btn-full">
            Revisar autorização
          </button>
          <Link to="/paciente/autorizacao" className="btn btn-secondary btn-full">
            Cancelar
          </Link>
        </section>
      </form>
    </AppShell>
  );
}
