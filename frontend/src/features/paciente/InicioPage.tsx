import { type FormEvent, useCallback, useEffect, useState } from "react";
import { useAppServices } from "../../app/AppContext";
import { Link } from "../../app/router";
import { AppShell } from "../../components/AppShell";
import { CartelaComprimidos } from "../../components/CartelaComprimidos";
import { ArrowRightIcon, BoxIcon, ClockIcon } from "../../components/Icons";
import { StatusBadge } from "../../components/StatusBadge";
import { calcularDiasRestantes, formatarMoeda } from "../../domain/formatters";
import type { CenarioDemo, ResumoPaciente } from "../../domain/types";

export function InicioPage() {
  const { store, modoDados } = useAppServices();
  const modoApi = modoDados === "api";
  const [resumo, setResumo] = useState<ResumoPaciente | null>(null);
  const [erroCarga, setErroCarga] = useState<string | null>(null);
  const [recadoTexto, setRecadoTexto] = useState("");
  const [avisoRecado, setAvisoRecado] = useState(false);
  const [erroRecado, setErroRecado] = useState<string | null>(null);
  const [enviandoRecado, setEnviandoRecado] = useState(false);

  const carregar = useCallback(async () => {
    setErroCarga(null);
    try {
      const dados = await store.paciente.obterResumo();
      setResumo(dados);
    } catch (erro) {
      setErroCarga(
        erro instanceof Error && erro.message
          ? erro.message
          : "Não foi possível carregar seus dados agora.",
      );
    }
  }, [store]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const handleEnviarRecado = async (e: FormEvent) => {
    e.preventDefault();
    if (!recadoTexto.trim()) return;
    setErroRecado(null);
    setAvisoRecado(false);
    setEnviandoRecado(true);
    try {
      const atualizado = await store.paciente.enviarRecado(recadoTexto);
      setResumo(atualizado);
      setRecadoTexto("");
      setAvisoRecado(true);
    } catch (erro) {
      setErroRecado(
        erro instanceof Error && erro.message
          ? erro.message
          : "Não foi possível enviar seu recado agora.",
      );
    } finally {
      setEnviandoRecado(false);
    }
  };

  const handleCenario = async (cenario: CenarioDemo) => {
    const atualizado = await store.paciente.aplicarCenarioDemo(cenario);
    setResumo(atualizado);
    setAvisoRecado(false);
  };

  if (erroCarga) {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">ÁREA DO PACIENTE</p>
          <h1 className="page-title">Não foi possível carregar</h1>
        </div>
        <div className="alert-box alert-error" role="alert">
          <strong>Erro ao consultar seus dados</strong>
          <span>{erroCarga}</span>
        </div>
        <button
          type="button"
          className="btn btn-primary"
          style={{ width: "fit-content" }}
          onClick={() => void carregar()}
        >
          Tentar novamente
        </button>
      </AppShell>
    );
  }

  if (!resumo) {
    return (
      <AppShell modo="paciente">
        <p className="body-text">Carregando…</p>
      </AppShell>
    );
  }

  // Estado vazio: sem autorização
  if (!resumo.mandato) {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">ÁREA DO PACIENTE</p>
          <h1 className="page-title">Comece pelo seu remédio</h1>
          <p className="page-subtitle">
            Olá, {resumo.nome}. Você ainda não tem uma autorização de reposição.
          </p>
        </div>

        <section className="card">
          <StatusBadge rotulo="Sem autorização" tom="info" icone="clock" />
          <h2 className="card-title">Você tem o controle</h2>
          <p className="body-text">
            Escolha o medicamento, as farmácias e quanto você autoriza gastar. Você pode desligar
            a reposição quando quiser.
          </p>
          <div className="btn-row">
            <Link to="/paciente/autorizacao/nova" className="btn btn-primary">
              Criar autorização
            </Link>
            {!modoApi && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => void handleCenario("padrao")}
              >
                Voltar à demonstração
              </button>
            )}
          </div>
        </section>
      </AppShell>
    );
  }

  // Estado autorização desligada / revogada
  if (resumo.mandato.situacao === "REVOGADO") {
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">ÁREA DO PACIENTE</p>
          <h1 className="page-title">Olá, {resumo.nome}</h1>
          <p className="page-subtitle">O Contínuo não fará novas compras automáticas.</p>
        </div>

        <section className="card">
          <StatusBadge rotulo="Reposição desligada" tom="danger" icone="x" />
          <h2 className="card-title">Você pode ativar quando quiser</h2>
          <p className="body-text">
            Suas compras anteriores continuam disponíveis no histórico. Para voltar a ter reposição
            automática, crie uma nova autorização.
          </p>
          <div className="btn-row">
            <Link to="/paciente/autorizacao/nova" className="btn btn-primary">
              Criar nova autorização
            </Link>
            <Link to="/paciente/historico" className="btn btn-secondary">
              Ver histórico
            </Link>
          </div>
        </section>
      </AppShell>
    );
  }

  // Estado autorização esgotada ou pendência NOVO_MANDATO (não aprovável)
  const exigeNovoMandato =
    resumo.mandato.situacao === "ESGOTADO" || resumo.pendencia?.tipo === "NOVO_MANDATO";
  if (exigeNovoMandato) {
    const motivoNovoMandato =
      resumo.pendencia?.tipo === "NOVO_MANDATO"
        ? resumo.pendencia.motivo
        : `As ${resumo.mandato.maxCompras} compras autorizadas foram usadas. O Contínuo não fará novas compras com esta autorização. Para continuar, crie uma nova autorização com os limites que você escolher.`;
    const rotuloBadge =
      resumo.pendencia?.tipo === "NOVO_MANDATO"
        ? "Nova autorização necessária"
        : `Limite de ${resumo.mandato.maxCompras} compras atingido`;
    const subtitulo =
      resumo.pendencia?.tipo === "NOVO_MANDATO"
        ? "Esta pendência não pode ser aprovada. Para continuar, crie uma nova autorização."
        : `Limite de ${resumo.mandato.maxCompras} compras atingido.`;
    return (
      <AppShell modo="paciente">
        <div className="page-header">
          <p className="eyebrow">AUTORIZAÇÃO ESGOTADA</p>
          <h1 className="page-title">Seu limite foi atingido</h1>
          <p className="page-subtitle">{subtitulo}</p>
        </div>

        <section className="card card-warning">
          <StatusBadge rotulo={rotuloBadge} tom="warning" icone="warn" />
          <p className="body-text">{motivoNovoMandato}</p>
          <div className="btn-row">
            <Link to="/paciente/autorizacao/nova" className="btn btn-primary">
              Criar nova autorização
            </Link>
            {!modoApi && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => void handleCenario("padrao")}
              >
                Voltar à demonstração
              </button>
            )}
          </div>
        </section>
      </AppShell>
    );
  }

  const diasRestantes = resumo.estoque
    ? calcularDiasRestantes(resumo.estoque.comprimidos, resumo.estoque.consumoDiario)
    : 0;
  const estoqueBaixo = diasRestantes <= 7;

  return (
    <AppShell modo="paciente">
      <div className="page-header">
        <p className="eyebrow">ÁREA DO PACIENTE</p>
        <h1 className="page-title">Olá, {resumo.nome}</h1>
        <p className="page-subtitle">
          Veja seu estoque e acompanhe a reposição do seu remédio.
        </p>
      </div>

      <div className="two-col">
        <div className="stack-md">
          <section className="card" aria-labelledby="estoque-titulo">
            <h2 id="estoque-titulo" className="card-title">
              Estoque em casa
            </h2>
            <p className="body-text">{resumo.mandato.produtoTitulo}</p>

            <div className="estoque-visual">
              <CartelaComprimidos
                ativos={resumo.estoque?.comprimidos ?? 0}
                total={30}
                variante={estoqueBaixo ? "alerta" : "ok"}
              />
              <div>
                <div className={`dias-numero ${estoqueBaixo ? "alerta" : "ok"}`}>
                  {diasRestantes}
                </div>
                <div className="kv-val-strong">dias restantes</div>
              </div>
            </div>

            {estoqueBaixo ? (
              <StatusBadge rotulo="Estoque baixo" tom="warning" icone="warn" />
            ) : (
              <StatusBadge rotulo="Estoque em dia" tom="success" icone="check" />
            )}
          </section>

          <section className="card" aria-label="Acompanhamento">
            <div className="info-item">
              <ClockIcon size={22} color="#0F766E" />
              <div className="kv-stack">
                <span className="kv-val-strong">Próxima verificação</span>
                <span className="card-subtitle">
                  {resumo.estoque?.proximaVerificacaoTexto ?? "A definir"}
                </span>
              </div>
            </div>

            <div className="info-item">
              <BoxIcon size={22} color="#0F766E" />
              <div className="kv-stack">
                <span className="kv-val-strong">Última compra</span>
                {resumo.ultimaCompra ? (
                  <span className="card-subtitle">
                    {resumo.ultimaCompra.dataTexto} · {resumo.ultimaCompra.farmacia} ·{" "}
                    {formatarMoeda(resumo.ultimaCompra.valorCentavos)}
                  </span>
                ) : (
                  <span className="card-subtitle">Nenhuma compra registrada ainda.</span>
                )}
              </div>
            </div>

            {resumo.ultimaCompra && (
              <Link
                to={`/paciente/compras/${encodeURIComponent(resumo.ultimaCompra.id)}`}
                className="btn btn-secondary"
                style={{ width: "fit-content" }}
              >
                Ver última compra
              </Link>
            )}
          </section>
        </div>

        <div className="stack-md">
          {resumo.pendencia && resumo.pendencia.tipo === "APROVACAO" ? (
            <section className="card card-warning" aria-labelledby="decisao-titulo">
              <StatusBadge rotulo="Precisamos da sua decisão" tom="warning" icone="warn" />
              <h2 id="decisao-titulo" className="card-title">
                Compra acima do limite
              </h2>
              <p className="body-text">{resumo.pendencia.motivo}</p>
              <Link to="/paciente/decisao" className="btn btn-primary btn-full">
                <ArrowRightIcon size={17} />
                <span>Revisar compra</span>
              </Link>
            </section>
          ) : resumo.pendencia ? (
            <section className="card card-warning" aria-labelledby="decisao-titulo">
              <StatusBadge rotulo="Acompanhamento necessário" tom="warning" icone="warn" />
              <h2 id="decisao-titulo" className="card-title">
                Verifique sua reposição
              </h2>
              <p className="body-text">{resumo.pendencia.motivo}</p>
              <Link to="/paciente/historico" className="btn btn-secondary btn-full">
                Ver histórico
              </Link>
            </section>
          ) : resumo.autorizacaoRecemCriada ? (
            <section className="card">
              <StatusBadge rotulo="Autorização ativa" tom="success" icone="check" />
              <h2 className="card-title">Tudo pronto para começar</h2>
              <p className="body-text">
                O Contínuo vai verificar seu estoque antes de comprar, respeitando seus limites.
              </p>
              <Link to="/paciente/autorizacao" className="btn btn-secondary btn-full">
                Ver minha autorização
              </Link>
            </section>
          ) : (
            <section className="card">
              <StatusBadge rotulo="Sem compra pendente" tom="info" icone="check" />
              <h2 className="card-title">Nenhuma ação agora</h2>
              <p className="body-text">
                Você pode acompanhar o resultado da última decisão no histórico.
              </p>
              <Link to="/paciente/historico" className="btn btn-secondary btn-full">
                Ver histórico
              </Link>
            </section>
          )}

          <section className="card" aria-label="Recado para a próxima verificação">
            <form className="stack-sm" onSubmit={(e) => void handleEnviarRecado(e)} style={{ gap: "14px" }}>
              <div className="field">
                <label className="field-label" htmlFor="recado-input">
                  Deixar um recado
                </label>
                <input
                  id="recado-input"
                  type="text"
                  maxLength={500}
                  className="field-input"
                  placeholder="Ex.: prefiro entrega à tarde"
                  value={recadoTexto}
                  onChange={(e) => {
                    setRecadoTexto(e.target.value);
                    setAvisoRecado(false);
                    setErroRecado(null);
                  }}
                />
              </div>
              <p className="small-note">
                É uma preferência para a próxima verificação. O recado não aumenta seus limites nem
                autoriza compras.
              </p>
              <button
                type="submit"
                className="btn btn-secondary btn-full"
                disabled={enviandoRecado}
              >
                {enviandoRecado ? "Enviando…" : "Enviar recado"}
              </button>
              {avisoRecado && (
                <div className="alert-box alert-success" role="status">
                  Recado enviado para a próxima verificação.
                </div>
              )}
              {erroRecado && (
                <div className="alert-box alert-error" role="alert">
                  <span>{erroRecado}</span>
                </div>
              )}
            </form>
          </section>

          {!modoApi && (
            <section className="card" aria-label="Cenários de demonstração">
              <span className="kv-val-strong">Explore outros cenários</span>
              <button
                type="button"
                className="btn btn-soft btn-full"
                onClick={() => void handleCenario("sem_autorizacao")}
              >
                Sem autorização
              </button>
              <button
                type="button"
                className="btn btn-soft btn-full"
                onClick={() => void handleCenario("esgotada")}
              >
                Autorização esgotada
              </button>
            </section>
          )}
        </div>
      </div>
    </AppShell>
  );
}
