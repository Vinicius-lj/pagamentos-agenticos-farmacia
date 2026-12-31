import { type FormEvent, useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { Link, useRouter } from "../../app/router";
import { AppShell } from "../../components/AppShell";
import { LockIcon } from "../../components/Icons";
import { formatarMoeda, parseValorReaisParaCentavos } from "../../domain/formatters";
import type { FarmaciaCatalogo, ProdutoCatalogo, RascunhoAutorizacao } from "../../domain/types";
import { ErroApi, ErroCodigoMfa, ErroCredenciais } from "../../services/api";
import { formatarDataLongaPtBr } from "../../services/apiBackend";

function dataIsoMaisDias(dias: number): string {
  const data = new Date();
  data.setDate(data.getDate() + dias);
  const ano = data.getFullYear();
  const mes = String(data.getMonth() + 1).padStart(2, "0");
  const dia = String(data.getDate()).padStart(2, "0");
  return `${ano}-${mes}-${dia}`;
}

export function NovaAutorizacaoPage() {
  const { store, modoDados, confirmarIdentidade } = useAppServices();
  const { navigate } = useRouter();
  const modoApi = modoDados === "api";

  const [produtos, setProdutos] = useState<ProdutoCatalogo[]>([]);
  const [farmacias, setFarmacias] = useState<FarmaciaCatalogo[]>([]);
  const [carregandoCatalogo, setCarregandoCatalogo] = useState(true);
  const [erroCatalogo, setErroCatalogo] = useState<string | null>(null);

  const [etapa, setEtapa] = useState<"formulario" | "revisao">("formulario");
  const [sku, setSku] = useState("losartana-50mg-30cp-lab-a");
  const [aceitaGenerico, setAceitaGenerico] = useState(true);
  const [farmaciaIds, setFarmaciaIds] = useState<string[]>(["farmacia-alfa", "farmacia-beta"]);
  const [consumoDiario, setConsumoDiario] = useState("1");
  const [comprimidosEmCasa, setComprimidosEmCasa] = useState("16");
  const [limiteCompra, setLimiteCompra] = useState("R$ 45,00");
  const [limiteTotal, setLimiteTotal] = useState("R$ 540,00");
  const [maxCompras, setMaxCompras] = useState("12");
  const [validade, setValidade] = useState(
    modoApi ? dataIsoMaisDias(300) : "18 de junho do próximo ano",
  );
  const [preferencia, setPreferencia] = useState(
    modoApi ? "" : "Ex.: prefiro entrega à tarde",
  );

  const [rascunho, setRascunho] = useState<RascunhoAutorizacao | null>(null);
  const [enviandoFormulario, setEnviandoFormulario] = useState(false);
  const [erroFormulario, setErroFormulario] = useState<string | null>(null);

  const [senha, setSenha] = useState("");
  const [codigo, setCodigo] = useState(modoApi ? "" : "123456");
  const [enviandoAssinatura, setEnviandoAssinatura] = useState(false);
  const [erroCodigo, setErroCodigo] = useState(false);
  const [erroAssinatura, setErroAssinatura] = useState<string | null>(null);

  useEffect(() => {
    let ativo = true;
    setCarregandoCatalogo(true);
    setErroCatalogo(null);

    void Promise.all([store.paciente.listarProdutos(), store.paciente.listarFarmacias()])
      .then(([prods, farms]) => {
        if (!ativo) return;
        setProdutos(prods);
        setFarmacias(farms);

        if (prods.length > 0) {
          setSku((atual) => {
            const encontrado = prods.find((p) => p.sku === atual && !p.retencaoReceita);
            if (encontrado) return encontrado.sku;
            const primeiroPermitido = prods.find((p) => !p.retencaoReceita);
            return primeiroPermitido?.sku ?? prods[0]!.sku;
          });
        }
        if (farms.length > 0 && modoApi) {
          setFarmaciaIds(farms.map((f) => f.farmaciaId));
        }
      })
      .catch((erro) => {
        if (!ativo) return;
        setErroCatalogo(
          erro instanceof Error && erro.message
            ? erro.message
            : "Não foi possível carregar os medicamentos e farmácias.",
        );
      })
      .finally(() => {
        if (ativo) setCarregandoCatalogo(false);
      });

    return () => {
      ativo = false;
    };
  }, [store, modoApi]);

  const produtoSelecionado = produtos.find((p) => p.sku === sku);
  const maxPorCompraCentavos = parseValorReaisParaCentavos(limiteCompra) || 4500;
  const maxTotalCentavos = parseValorReaisParaCentavos(limiteTotal) || 54000;
  const maxComprasNum = Math.max(1, Number.parseInt(maxCompras, 10) || 12);
  const consumoNum = Math.max(1, Number.parseInt(consumoDiario, 10) || 1);
  const estoqueNum = Math.max(0, Number.parseInt(comprimidosEmCasa, 10) || 0);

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
    setErroAssinatura(null);

    if (modoApi && store.paciente.assinarAutorizacao && rascunho) {
      setEnviandoAssinatura(true);
      try {
        const novaSessao = await confirmarIdentidade(senha, codigoParaUsar);
        await store.paciente.assinarAutorizacao(
          rascunho.mandateId,
          rascunho.resumo,
          novaSessao.token,
        );
        navigate("/paciente");
      } catch (erro) {
        if (erro instanceof ErroCredenciais) {
          setErroAssinatura(erro.message || "E-mail ou senha incorretos.");
        } else if (erro instanceof ErroCodigoMfa) {
          setCodigo(codigoParaUsar);
          setErroCodigo(true);
          setErroAssinatura(erro.message || "Código incorreto. Tente novamente.");
        } else if (erro instanceof ErroApi) {
          setErroAssinatura(erro.message);
        } else {
          setErroAssinatura(
            erro instanceof Error && erro.message
              ? erro.message
              : "Não foi possível assinar a autorização.",
          );
        }
      } finally {
        setEnviandoAssinatura(false);
      }
      return;
    }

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
      } else {
        setErroAssinatura(
          erro instanceof Error && erro.message
            ? erro.message
            : "Não foi possível assinar a autorização.",
        );
      }
    }
  };

  const handleRevisar = async (e: FormEvent) => {
    e.preventDefault();
    setErroFormulario(null);
    if (produtoSelecionado?.retencaoReceita) return;

    if (modoApi && store.paciente.rascunharAutorizacao) {
      setEnviandoFormulario(true);
      try {
        const novoRascunho = await store.paciente.rascunharAutorizacao({
          sku,
          aceitaGenerico,
          farmaciaIds,
          consumoDiario: consumoNum,
          comprimidosEmCasa: estoqueNum,
          maxPorCompraCentavos,
          maxTotalCentavos,
          maxCompras: maxComprasNum,
          validoAteTexto: validade,
          validoAteIso: validade,
          preferencia,
        });
        setRascunho(novoRascunho);
        setSenha("");
        setCodigo("");
        setErroCodigo(false);
        setErroAssinatura(null);
        setEtapa("revisao");
      } catch (erro) {
        setErroFormulario(
          erro instanceof Error && erro.message
            ? erro.message
            : "Não foi possível revisar sua autorização. Confira os dados e tente novamente.",
        );
      } finally {
        setEnviandoFormulario(false);
      }
      return;
    }

    setEtapa("revisao");
  };

  const handleAssinarSubmit = (e: FormEvent) => {
    e.preventDefault();
    void assinar(codigo);
  };

  if (etapa === "revisao") {
    const pedidoRevisao = rascunho?.pedido;
    const tituloMedicamento =
      pedidoRevisao?.titulo ?? produtoSelecionado?.titulo ?? "Medicamento autorizado";
    const aceitaGenRevisao = pedidoRevisao ? pedidoRevisao.aceitaGenerico : aceitaGenerico;
    const nomesFarmacias = pedidoRevisao
      ? pedidoRevisao.farmacias.map((f) => f.nome).join(" e ")
      : farmacias
          .filter((f) => farmaciaIds.includes(f.farmaciaId))
          .map((f) => f.nome)
          .join(" e ");
    const consumoRevisao = pedidoRevisao?.consumoDiario ?? consumoNum;
    const estoqueRevisao = pedidoRevisao?.comprimidosEmCasa ?? estoqueNum;
    const maxCompraRevisao = pedidoRevisao?.maxPorCompraCentavos ?? maxPorCompraCentavos;
    const maxTotalRevisao = pedidoRevisao?.maxTotalCentavos ?? maxTotalCentavos;
    const maxComprasRevisao = pedidoRevisao?.maxCompras ?? maxComprasNum;
    const intervaloRevisao = pedidoRevisao?.intervaloMinimoDias ?? 25;
    const validadeRevisao = pedidoRevisao
      ? formatarDataLongaPtBr(pedidoRevisao.validoAte)
      : validade;
    const preferenciaRevisao = pedidoRevisao ? pedidoRevisao.preferencia : preferencia;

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
                <span className="kv-val">{tituloMedicamento}</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Genérico</span>
                <span className="kv-val">
                  {aceitaGenRevisao ? "Sim, aceito genérico" : "Somente referência"}
                </span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Farmácias autorizadas</span>
                <span className="kv-val">{nomesFarmacias}</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Uso e estoque inicial</span>
                <span className="kv-val">
                  {consumoRevisao} comprimido por dia · {estoqueRevisao} em casa
                </span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Limite por compra</span>
                <span className="kv-val">{formatarMoeda(maxCompraRevisao)}, com frete</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Limite total</span>
                <span className="kv-val">{formatarMoeda(maxTotalRevisao)}</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Máximo de compras</span>
                <span className="kv-val">{maxComprasRevisao} compras</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Intervalo mínimo</span>
                <span className="kv-val">{intervaloRevisao} dias entre compras</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Validade</span>
                <span className="kv-val">Até {validadeRevisao}</span>
              </div>
              <div className="kv-stack">
                <span className="kv-key">Preferência de entrega</span>
                <span className="kv-val">{preferenciaRevisao || "Nenhuma"}</span>
              </div>
            </div>
          </section>

          <section className="card">
            <span className="badge badge-info">
              <LockIcon size={16} />
              <span>{modoApi ? "Assinatura com confirmação" : "Assinatura de demonstração"}</span>
            </span>
            <h2 className="card-title">
              {modoApi ? "Confirmar com senha e código" : "Assinar com um código"}
            </h2>
            <p className="body-text">
              {modoApi
                ? "Para proteger sua autorização, digite sua senha e um código novo do aplicativo autenticador."
                : "Compras fora das regras precisam da sua aprovação. Você pode desligar a reposição quando quiser."}
            </p>

            <form className="stack-sm" onSubmit={handleAssinarSubmit} style={{ gap: "14px" }}>
              {modoApi && (
                <div className="field">
                  <label className="field-label" htmlFor="assinar-senha">
                    Sua senha
                  </label>
                  <input
                    id="assinar-senha"
                    type="password"
                    autoComplete="current-password"
                    placeholder="Digite sua senha"
                    className="field-input"
                    value={senha}
                    onChange={(e) => {
                      setSenha(e.target.value);
                      setErroAssinatura(null);
                    }}
                    required
                  />
                </div>
              )}

              <div className="field">
                <label className="field-label" htmlFor="assinar-codigo">
                  Código de 6 números
                </label>
                <input
                  id="assinar-codigo"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  maxLength={6}
                  placeholder={modoApi ? "000000" : undefined}
                  className="field-input"
                  value={codigo}
                  onChange={(e) => {
                    setCodigo(e.target.value);
                    setErroCodigo(false);
                    setErroAssinatura(null);
                  }}
                  required
                />
              </div>

              {(erroCodigo || erroAssinatura) && (
                <div className="alert-box alert-error" role="alert">
                  <strong>{erroCodigo ? "Código incorreto" : "Não foi possível assinar"}</strong>
                  <span>
                    {erroAssinatura ?? "Nada foi assinado. Use 123456 para tentar de novo."}
                  </span>
                </div>
              )}

              {!modoApi && erroCodigo ? (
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
                  <button
                    type="submit"
                    className="btn btn-primary btn-full"
                    disabled={enviandoAssinatura}
                  >
                    {enviandoAssinatura ? "Assinando…" : "Assinar autorização"}
                  </button>
                  {!modoApi && (
                    <button
                      type="button"
                      className="btn btn-secondary btn-full"
                      onClick={() => void assinar("000000")}
                    >
                      Testar código 000000
                    </button>
                  )}
                </>
              )}

              <button
                type="button"
                className="btn btn-secondary btn-full"
                disabled={enviandoAssinatura}
                onClick={() => {
                  setEtapa("formulario");
                  setErroCodigo(false);
                  setErroAssinatura(null);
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
          {modoApi
            ? "Defina as regras da sua reposição automática."
            : "Defina as regras de compra. Estes são dados preenchidos para a demonstração."}
        </p>
      </div>

      {erroCatalogo && (
        <div className="alert-box alert-error" role="alert">
          <strong>Não foi possível carregar o catálogo</strong>
          <span>{erroCatalogo}</span>
        </div>
      )}

      <form className="two-col" onSubmit={(e) => void handleRevisar(e)}>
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
              disabled={carregandoCatalogo || produtos.length === 0}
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
                max={10}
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
                max={1000}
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
            {modoApi ? (
              <input
                id="nova-validade"
                type="date"
                min={dataIsoMaisDias(1)}
                max={dataIsoMaisDias(365)}
                className="field-input"
                value={validade}
                onChange={(e) => setValidade(e.target.value)}
                required
              />
            ) : (
              <input
                id="nova-validade"
                type="text"
                className="field-input"
                value={validade}
                onChange={(e) => setValidade(e.target.value)}
                required
              />
            )}
          </div>

          <div className="field">
            <label className="field-label" htmlFor="nova-preferencia">
              Preferência de entrega
            </label>
            <input
              id="nova-preferencia"
              type="text"
              maxLength={300}
              placeholder={modoApi ? "Ex.: prefiro entrega à tarde" : undefined}
              className="field-input"
              value={preferencia}
              onChange={(e) => setPreferencia(e.target.value)}
            />
            <span className="small-note">A preferência não aumenta seus limites.</span>
          </div>

          {erroFormulario && (
            <div className="alert-box alert-error" role="alert">
              <strong>Confira os dados</strong>
              <span>{erroFormulario}</span>
            </div>
          )}

          <button
            type="submit"
            className="btn btn-primary btn-full"
            disabled={enviandoFormulario || carregandoCatalogo || produtos.length === 0}
          >
            {enviandoFormulario ? "Preparando revisão…" : "Revisar autorização"}
          </button>
          <Link to="/paciente/autorizacao" className="btn btn-secondary btn-full">
            Cancelar
          </Link>
        </section>
      </form>
    </AppShell>
  );
}
