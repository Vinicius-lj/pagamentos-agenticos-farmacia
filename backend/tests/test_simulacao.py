"""Testes da simulação pareada do KPI e da fórmula anual de viabilidade."""

import json
import math
import random
import re
from pathlib import Path

from continuo.indicadores.simulacao import (
    CENARIOS_PADRAO,
    DISTRIBUICAO_REGIOES,
    SEEDS_PADRAO,
    ConfigCenario,
    _gerar_ofertas_mercado,
    _simular_paciente_continuo,
    _simular_paciente_manual,
    construir_coorte_fixa,
    gerar_resultado_completo,
)
from continuo.indicadores.viabilidade import calcular_estimativa_viabilidade

RAIZ = Path(__file__).resolve().parent.parent.parent
JSON_BACKEND = RAIZ / "backend" / "src" / "continuo" / "indicadores" / "resultado_simulado.json"
JSON_FRONTEND = RAIZ / "frontend" / "src" / "services" / "indicadoresSimulados.json"

# Vetores compartilhados com frontend/src/domain/viabilidade.test.ts
VETORES_VIABILIDADE = [
    {
        "nome": "base_atual_saldo_negativo",
        "entrada": {
            "pacientes": 1000,
            "pct_aderentes_continuo": 96.97,
            "pct_aderentes_manual": 71.93,
            "mensalidade_reais": 10.0,
            "custo_internacao_reais": 8000.0,
            "taxa_internacao_anual": 0.15,
            "reducao_esperada": 0.25,
        },
        "esperado": {
            "economiaAnualReais": 75120.0,
            "custoProgramaAnualReais": 120000.0,
            "saldoAnualReais": -44880.0,
            "internacoesEvitadasAno": 9.39,
            "internacoesEquilibrioAno": 15.0,
            "internacoesEquilibrioMes": 1.25,
            "mensalidadeEquilibrioReais": 6.26,
        },
    },
    {
        "nome": "saldo_positivo_base_anterior",
        "entrada": {
            "pacientes": 1000,
            "pct_aderentes_continuo": 96.43,
            "pct_aderentes_manual": 50.4,
            "mensalidade_reais": 10.0,
            "custo_internacao_reais": 8000.0,
            "taxa_internacao_anual": 0.15,
            "reducao_esperada": 0.25,
        },
        "esperado": {
            "economiaAnualReais": 138090.0,
            "custoProgramaAnualReais": 120000.0,
            "saldoAnualReais": 18090.0,
            "internacoesEvitadasAno": 17.26125,
            "internacoesEquilibrioAno": 15.0,
            "internacoesEquilibrioMes": 1.25,
            "mensalidadeEquilibrioReais": 11.5075,
        },
    },
    {
        "nome": "ponto_equilibrio_exato",
        "entrada": {
            "pacientes": 1000,
            "pct_aderentes_continuo": 80.0,
            "pct_aderentes_manual": 50.0,
            "mensalidade_reais": 10.0,
            "custo_internacao_reais": 8000.0,
            "taxa_internacao_anual": 0.20,
            "reducao_esperada": 0.25,
        },
        "esperado": {
            "economiaAnualReais": 120000.0,
            "custoProgramaAnualReais": 120000.0,
            "saldoAnualReais": 0.0,
            "internacoesEvitadasAno": 15.0,
            "internacoesEquilibrioAno": 15.0,
            "internacoesEquilibrioMes": 1.25,
            "mensalidadeEquilibrioReais": 10.0,
        },
    },
    {
        "nome": "ganho_zero_sem_divisao_por_zero",
        "entrada": {
            "pacientes": 500,
            "pct_aderentes_continuo": 50.0,
            "pct_aderentes_manual": 50.0,
            "mensalidade_reais": 12.0,
            "custo_internacao_reais": 6000.0,
            "taxa_internacao_anual": 0.15,
            "reducao_esperada": 0.25,
        },
        "esperado": {
            "economiaAnualReais": 0.0,
            "custoProgramaAnualReais": 72000.0,
            "saldoAnualReais": -72000.0,
            "internacoesEvitadasAno": 0.0,
            "internacoesEquilibrioAno": 12.0,
            "internacoesEquilibrioMes": 1.0,
            "reducaoEquilibrio": None,
            "mensalidadeEquilibrioReais": 0.0,
        },
    },
]


def test_coorte_fixa_tem_100_pacientes_e_distribuicao_esperada():
    coorte_a = construir_coorte_fixa()
    coorte_b = construir_coorte_fixa()

    assert coorte_a == coorte_b
    assert len(coorte_a) == 100

    contagem: dict[str, int] = {}
    for paciente in coorte_a:
        contagem[paciente.regiao] = contagem.get(paciente.regiao, 0) + 1
    assert contagem == dict(DISTRIBUICAO_REGIOES)
    assert sum(contagem.values()) == 100


def test_conservacao_de_estoque_nos_dois_regimes():
    coorte = construir_coorte_fixa()
    cenario = CENARIOS_PADRAO[0]
    ofertas = _gerar_ofertas_mercado(random.Random(42), cenario)
    rng_m = random.Random(100)
    rng_c = random.Random(200)

    for p in coorte:
        res_m = _simular_paciente_manual(p, ofertas, rng_m, "pontual", 3)
        res_c = _simular_paciente_continuo(p, ofertas, rng_c, cenario, "pontual", 3)
        assert (
            res_m["estoque_inicial"] + res_m["comprimidos_entregues"] - res_m["comprimidos_consumidos"]
            == res_m["estoque_final"]
        )
        assert (
            res_c["estoque_inicial"] + res_c["comprimidos_entregues"] - res_c["comprimidos_consumidos"]
            == res_c["estoque_final"]
        )


def test_compra_propria_apos_recusa_de_excecao():
    paciente = construir_coorte_fixa()[0]
    cenario = ConfigCenario(
        id="teste_recusa",
        titulo="Teste recusa",
        descricao="Todas as ofertas acima do limite e sem aprovação.",
        desfavoravel_ao_continuo=True,
        prop_pontual=1.0,
        prop_atraso_curto=0.0,
        prop_abandono=0.0,
        limite_por_compra_centavos=100,
        prob_aprovar_excecao=0.0,
        prob_revogacao_6m=0.0,
        prob_desistencia_6m=0.0,
        prob_falha_entrega=0.0,
    )
    ofertas = _gerar_ofertas_mercado(random.Random(7), cenario)
    resultado = _simular_paciente_continuo(
        paciente, ofertas, random.Random(11), cenario, "pontual", 3
    )

    assert resultado["compras_proprias"] > 0
    assert resultado["compras"] == resultado["compras_proprias"]
    assert resultado["aderente80"] is True


def test_explicacao_compras_usa_virgula_decimal_e_limitacoes_presentes():
    dados = json.loads(JSON_BACKEND.read_text(encoding="utf-8"))
    texto = dados["explicacaoCompras"]
    assert "," in texto
    assert re.search(r"\d+\.\d+", texto) is None
    assert dados["hipoteses"]["compraPropriaAposRecusa"] is True

    limitacoes = dados["limitacoes"]
    assert len(limitacoes) == 4
    juntas = " ".join(limitacoes).lower()
    assert "anualiza" in juntas
    assert "crescem ao longo dos meses" in juntas
    assert "tomou o comprimido" in juntas
    assert "proporções de perfil escolhidas" in juntas


def test_simulacao_usa_30_seeds_sem_llm_e_friccoes_documentadas():
    assert len(SEEDS_PADRAO) == 30
    assert any(c.desfavoravel_ao_continuo for c in CENARIOS_PADRAO)
    assert any(c.id == "base_anterior" for c in CENARIOS_PADRAO)

    resultado_a = gerar_resultado_completo(seeds=(1, 2, 3))
    resultado_b = gerar_resultado_completo(seeds=(1, 2, 3))
    assert resultado_a == resultado_b

    assert resultado_a["dadosSimulados"] is True
    assert resultado_a["usaLlm"] is False
    assert resultado_a["populacaoSimulada"] == 100
    assert resultado_a["limiarAdesaoPercentual"] == 80
    assert resultado_a["hipoteses"]["probRevogacao6m"] > 0
    assert resultado_a["hipoteses"]["probDesistencia6m"] > 0
    assert resultado_a["hipoteses"]["probFalhaEntrega"] > 0
    assert "após ver os resultados" in resultado_a["hipoteses"]["notaAlteracaoBase"]
    assert resultado_a["viabilidadePadrao"]["ehEstimativa"] is True

    for chave in (
        "pctAderentesManual",
        "pctAderentesContinuo",
        "diasSemRemedioManualMes",
        "diasSemRemedioContinuoMes",
        "gastoMedioManualCentavos",
        "gastoMedioContinuoCentavos",
        "gastoTotalPacienteManualCentavos",
        "gastoTotalPacienteContinuoCentavos",
    ):
        faixa = resultado_a[chave]
        assert faixa["minimo"] <= faixa["media"] <= faixa["maximo"]


def test_formula_viabilidade_anual_vetores_compartilhados():
    for vetor in VETORES_VIABILIDADE:
        obtido = calcular_estimativa_viabilidade(**vetor["entrada"])
        assert obtido["ehEstimativa"] is True
        for chave, esperado in vetor["esperado"].items():
            if esperado is None:
                assert obtido[chave] is None, f"{vetor['nome']}.{chave}"
            else:
                assert math.isclose(
                    obtido[chave],
                    esperado,
                    rel_tol=1e-9,
                    abs_tol=1e-9,
                ), f"{vetor['nome']}.{chave}: {obtido[chave]} != {esperado}"


def test_jsons_backend_e_frontend_estao_sincronizados_e_base_respeita_30_8():
    assert JSON_BACKEND.exists()
    assert JSON_FRONTEND.exists()
    texto_backend = JSON_BACKEND.read_text(encoding="utf-8")
    texto_frontend = JSON_FRONTEND.read_text(encoding="utf-8")
    assert texto_backend == texto_frontend

    dados = json.loads(texto_backend)
    assert dados["quantidadeSeeds"] == 30
    assert dados["populacaoSimulada"] == 100
    assert dados["usaLlm"] is False
    assert dados["dadosSimulados"] is True

    # Não adesão manual MEDIDA no cenário base deve ser <= 30,8%.
    nao_adesao_manual = 100.0 - dados["pctAderentesManual"]["media"]
    assert nao_adesao_manual <= 30.8, f"não adesão manual medida: {nao_adesao_manual:.2f}%"

    # Cenário base anterior permanece visível e todos os cenários têm gasto total e saldo.
    ids = {c["id"] for c in dados["sensibilidade"]}
    assert "base" in ids
    assert "base_anterior" in ids
    assert any(c["desfavoravelAoContinuo"] for c in dados["sensibilidade"])
    for cen in dados["sensibilidade"]:
        assert "gastoTotalPacienteManualCentavos" in cen
        assert "gastoTotalPacienteContinuoCentavos" in cen
        assert "saldoAnualReais" in cen["viabilidadePadrao"]
        assert cen["viabilidadePadrao"]["ehEstimativa"] is True

    # Conservação do balanço médio de comprimidos.
    assert math.isclose(
        dados["estoqueInicialMedioComprimidos"]
        + dados["comprimidosEntreguesMedioContinuo"]
        - dados["comprimidosConsumidosMedioContinuo"],
        dados["estoqueFinalMedioContinuoComprimidos"],
        abs_tol=0.02,
    )
    assert math.isclose(
        dados["estoqueInicialMedioComprimidos"]
        + dados["comprimidosEntreguesMedioManual"]
        - dados["comprimidosConsumidosMedioManual"],
        dados["estoqueFinalMedioManualComprimidos"],
        abs_tol=0.02,
    )

    # Fricções reais no Contínuo geram média < 100% no base.
    assert dados["revogacoesContinuoMedia"] > 0
    assert dados["desistenciasContinuoMedia"] > 0
    assert dados["falhasEntregaContinuoMedia"] > 0
    assert dados["pctAderentesContinuo"]["media"] < 100.0

    # Nenhuma contagem ou métrica de grupos ocultos.
    assert "regioesBase" not in dados["hipoteses"]
    ocultas = [r for r in dados["regioes"] if r["oculta"]]
    assert len(ocultas) >= 2
    assert {r["regiao"] for r in ocultas} == {"Centro-Oeste", "Norte"}
    for regiao in ocultas:
        assert regiao["pacientes"] is None
        assert regiao["pctAderentesManual"] is None
        assert regiao["pctAderentesContinuo"] is None
        assert regiao["diasSemRemedioManualMes"] is None
        assert regiao["diasSemRemedioContinuoMes"] is None
