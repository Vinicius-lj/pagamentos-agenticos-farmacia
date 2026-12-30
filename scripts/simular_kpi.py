"""Executa a simulação pareada do KPI e grava o JSON no backend e no frontend.

    python scripts/simular_kpi.py

Nenhum número do painel ou do README deve ser digitado manualmente: este script
é a fonte única dos dados simulados.
"""

import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "backend" / "src"))

from continuo.indicadores.simulacao import gerar_resultado_completo  # noqa: E402

DESTINO_BACKEND = RAIZ / "backend" / "src" / "continuo" / "indicadores" / "resultado_simulado.json"
DESTINO_FRONTEND = RAIZ / "frontend" / "src" / "services" / "indicadoresSimulados.json"


def _fmt_faixa(faixa: dict[str, float], sufixo: str = "") -> str:
    return f"{faixa['media']:.2f}{sufixo} ({faixa['minimo']:.2f}–{faixa['maximo']:.2f}{sufixo})"


def _fmt_brl(valor: float) -> str:
    sinal = "-" if valor < 0 else ""
    abs_val = abs(valor)
    inteiro, dec = f"{abs_val:,.2f}".split(".")
    inteiro_br = inteiro.replace(",", ".")
    return f"{sinal}R$ {inteiro_br},{dec}"


def principal() -> None:
    resultado = gerar_resultado_completo()
    conteudo = json.dumps(resultado, ensure_ascii=False, indent=2) + "\n"

    DESTINO_BACKEND.write_text(conteudo, encoding="utf-8")
    DESTINO_FRONTEND.write_text(conteudo, encoding="utf-8")

    nao_adesao_manual = 100.0 - resultado["pctAderentesManual"]["media"]
    print("=== Simulação KPI Contínuo (regra em código, sem LLM) ===")
    print(
        f"Coorte fixa: {resultado['populacaoSimulada']} pacientes | "
        f"{resultado['horizonteDias']} dias | {resultado['quantidadeSeeds']} seeds"
    )
    print(f"Arquivos gerados:\n  - {DESTINO_BACKEND}\n  - {DESTINO_FRONTEND}\n")

    print("Cenário base (média e faixa mín–máx nas 30 seeds):")
    print(f"  % aderentes >= 80% (Manual):     {_fmt_faixa(resultado['pctAderentesManual'], '%')}")
    print(f"  Não adesão manual medida:        {nao_adesao_manual:.2f}%")
    print(f"  % aderentes >= 80% (Contínuo):   {_fmt_faixa(resultado['pctAderentesContinuo'], '%')}")
    print(f"  Dias sem remédio/pac./mês (M):   {_fmt_faixa(resultado['diasSemRemedioManualMes'])}")
    print(f"  Dias sem remédio/pac./mês (C):   {_fmt_faixa(resultado['diasSemRemedioContinuoMes'])}")
    print(
        f"  Gasto médio/compra (Manual):     {_fmt_brl(resultado['gastoMedioManualCentavos']['media'] / 100)} "
        f"({_fmt_brl(resultado['gastoMedioManualCentavos']['minimo'] / 100)}–{_fmt_brl(resultado['gastoMedioManualCentavos']['maximo'] / 100)})"
    )
    print(
        f"  Gasto médio/compra (Contínuo):   {_fmt_brl(resultado['gastoMedioContinuoCentavos']['media'] / 100)} "
        f"({_fmt_brl(resultado['gastoMedioContinuoCentavos']['minimo'] / 100)}–{_fmt_brl(resultado['gastoMedioContinuoCentavos']['maximo'] / 100)})"
    )
    print(
        f"  Gasto total/pac. 6m (Manual):    {_fmt_brl(resultado['gastoTotalPacienteManualCentavos']['media'] / 100)} "
        f"({_fmt_brl(resultado['gastoTotalPacienteManualCentavos']['minimo'] / 100)}–{_fmt_brl(resultado['gastoTotalPacienteManualCentavos']['maximo'] / 100)})"
    )
    print(
        f"  Gasto total/pac. 6m (Contínuo):  {_fmt_brl(resultado['gastoTotalPacienteContinuoCentavos']['media'] / 100)} "
        f"({_fmt_brl(resultado['gastoTotalPacienteContinuoCentavos']['minimo'] / 100)}–{_fmt_brl(resultado['gastoTotalPacienteContinuoCentavos']['maximo'] / 100)})"
    )
    print(f"  Compras médias (Manual):         {resultado['totalComprasManualMedia']}")
    print(f"  Compras médias (Contínuo):       {resultado['totalComprasContinuoMedia']}")

    print("\nBalanço de estoque por paciente ao fim de 180 dias:")
    print(f"  Estoque inicial médio:           {resultado['estoqueInicialMedioComprimidos']:.2f} comp.")
    print(
        f"  Manual:   +{resultado['comprimidosEntreguesMedioManual']:.2f} entregues, "
        f"-{resultado['comprimidosConsumidosMedioManual']:.2f} consumidos = "
        f"{resultado['estoqueFinalMedioManualComprimidos']:.2f} em casa | "
        f"{resultado['pedidosEmTransitoFimManualMedia']:.2f} pedidos em trânsito"
    )
    print(
        f"  Contínuo: +{resultado['comprimidosEntreguesMedioContinuo']:.2f} entregues, "
        f"-{resultado['comprimidosConsumidosMedioContinuo']:.2f} consumidos = "
        f"{resultado['estoqueFinalMedioContinuoComprimidos']:.2f} em casa | "
        f"{resultado['pedidosEmTransitoFimContinuoMedia']:.2f} pedidos em trânsito"
    )
    print(
        f"  Fricções Contínuo (média/seed):  {resultado['revogacoesContinuoMedia']:.2f} revogações, "
        f"{resultado['desistenciasContinuoMedia']:.2f} desistências, "
        f"{resultado['falhasEntregaContinuoMedia']:.2f} falhas de entrega"
    )

    print("\nEvolução mensal (dias sem remédio por paciente):")
    for mes in resultado["evolucaoMensal"]:
        print(f"  {mes['mes']}: Manual {mes['diasSemRemedioManual']:.2f} | Contínuo {mes['diasSemRemedioContinuo']:.2f}")

    print("\nRegiões após supressão de privacidade no backend:")
    for regiao in resultado["regioes"]:
        if regiao["oculta"]:
            print(f"  {regiao['regiao']}: OCULTA")
        else:
            print(
                f"  {regiao['regiao']} ({regiao['pacientes']} pac.): "
                f"M {regiao['pctAderentesManual']:.2f}% ({regiao['diasSemRemedioManualMes']:.2f} d/m) | "
                f"C {regiao['pctAderentesContinuo']:.2f}% ({regiao['diasSemRemedioContinuoMes']:.2f} d/m)"
            )

    print("\nAnálise de sensibilidade (com gasto total/pac. e saldo anual da operadora):")
    for cen in resultado["sensibilidade"]:
        tag = " [desfavorável ao Contínuo]" if cen["desfavoravelAoContinuo"] else ""
        saldo = cen["viabilidadePadrao"]["saldoAnualReais"]
        print(
            f"  - {cen['titulo']}{tag}: "
            f"M {_fmt_faixa(cen['pctAderentesManual'], '%')} | "
            f"C {_fmt_faixa(cen['pctAderentesContinuo'], '%')} | "
            f"dias/mês M {cen['diasSemRemedioManualMes']['media']:.2f} vs C {cen['diasSemRemedioContinuoMes']['media']:.2f} | "
            f"gasto 6m/pac M {_fmt_brl(cen['gastoTotalPacienteManualCentavos']['media'] / 100)} vs C {_fmt_brl(cen['gastoTotalPacienteContinuoCentavos']['media'] / 100)} | "
            f"saldo/ano {_fmt_brl(saldo)}"
        )

    vp = resultado["viabilidadePadrao"]
    p = vp["premissas"]
    r = vp["resultado"]
    print("\nEstimativa financeira padrão (anual, SEMPRE estimativa):")
    print(
        f"  Premissas: {p['pacientes']} pac., mensalidade {_fmt_brl(p['mensalidadeReais'])}/mês, "
        f"internação {_fmt_brl(p['custoInternacaoReais'])}, taxa {p['taxaInternacaoAnual'] * 100:.0f}%/ano, "
        f"redução esperada {p['reducaoEsperada'] * 100:.0f}%"
    )
    print(f"  Internações evitadas/ano:  {r['internacoesEvitadasAno']:.2f}")
    print(f"  Economia anual estimada:   {_fmt_brl(r['economiaAnualReais'])}")
    print(f"  Custo anual do programa:   {_fmt_brl(r['custoProgramaAnualReais'])}")
    print(f"  Saldo anual estimado:      {_fmt_brl(r['saldoAnualReais'])}")
    if r["internacoesEquilibrioMes"] is not None:
        print(f"  Ponto de equilíbrio:       {r['internacoesEquilibrioMes']:.2f} internações/mês ({r['internacoesEquilibrioAno']:.2f}/ano)")
    if r["reducaoEquilibrio"] is not None:
        print(f"  Redução p/ equilíbrio:     {r['reducaoEquilibrio'] * 100:.1f}%")
    if r["mensalidadeEquilibrioReais"] is not None:
        print(f"  Mensalidade p/ equilíbrio: {_fmt_brl(r['mensalidadeEquilibrioReais'])}/pac./mês")


if __name__ == "__main__":
    principal()
