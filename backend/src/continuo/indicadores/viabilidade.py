"""Estimativa anual de economia potencial e ponto de equilíbrio.

Fórmula oficial (sempre apresentada como estimativa, não comprovação clínica):
  economiaAnual = pacientes * (pctAderentesContinuo - pctAderentesManual) / 100
                  * taxaInternacaoAnual * reducaoEsperada * custoInternacaoReais
  custoProgramaAnual = pacientes * mensalidadeReais * 12
  saldoAnual = economiaAnual - custoProgramaAnual

Quando o saldo é negativo, ele permanece negativo (não é limitado a zero).
"""

from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class PremissasViabilidade:
    pacientes: int = 1000
    mensalidadeReais: float = 10.0
    custoInternacaoReais: float = 8000.0
    taxaInternacaoAnual: float = 0.15
    reducaoEsperada: float = 0.25

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def calcular_estimativa_viabilidade(
    *,
    pacientes: int | float,
    pct_aderentes_continuo: float,
    pct_aderentes_manual: float,
    mensalidade_reais: float,
    custo_internacao_reais: float,
    taxa_internacao_anual: float,
    reducao_esperada: float,
) -> dict[str, Any]:
    """Calcula a estimativa financeira anual mantendo valores negativos intactos."""
    ganho_aderencia = (pct_aderentes_continuo - pct_aderentes_manual) / 100.0
    internacoes_evitadas_ano = (
        pacientes * ganho_aderencia * taxa_internacao_anual * reducao_esperada
    )
    economia_anual_reais = internacoes_evitadas_ano * custo_internacao_reais
    custo_programa_anual_reais = pacientes * mensalidade_reais * 12.0
    saldo_anual_reais = economia_anual_reais - custo_programa_anual_reais

    internacoes_equilibrio_ano = (
        custo_programa_anual_reais / custo_internacao_reais
        if custo_internacao_reais > 0
        else None
    )
    internacoes_equilibrio_mes = (
        internacoes_equilibrio_ano / 12.0
        if internacoes_equilibrio_ano is not None
        else None
    )

    denominador_reducao = (
        pacientes * ganho_aderencia * taxa_internacao_anual * custo_internacao_reais
    )
    reducao_equilibrio = (
        custo_programa_anual_reais / denominador_reducao
        if denominador_reducao > 0
        else None
    )
    mensalidade_equilibrio_reais = (
        economia_anual_reais / (pacientes * 12.0)
        if pacientes > 0
        else None
    )

    return {
        "ehEstimativa": True,
        "ganhoAderencia": ganho_aderencia,
        "internacoesEvitadasAno": internacoes_evitadas_ano,
        "economiaAnualReais": economia_anual_reais,
        "custoProgramaAnualReais": custo_programa_anual_reais,
        "saldoAnualReais": saldo_anual_reais,
        "internacoesEquilibrioAno": internacoes_equilibrio_ano,
        "internacoesEquilibrioMes": internacoes_equilibrio_mes,
        "reducaoEquilibrio": reducao_equilibrio,
        "mensalidadeEquilibrioReais": mensalidade_equilibrio_reais,
    }
