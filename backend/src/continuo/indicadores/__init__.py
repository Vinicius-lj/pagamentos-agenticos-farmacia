"""Indicadores agregados, privacidade e simulação do KPI do Contínuo."""

from continuo.indicadores.privacidade import MINIMO_PACIENTES_VISIVEL, proteger_grupos
from continuo.indicadores.viabilidade import PremissasViabilidade, calcular_estimativa_viabilidade

__all__ = [
    "MINIMO_PACIENTES_VISIVEL",
    "PremissasViabilidade",
    "calcular_estimativa_viabilidade",
    "proteger_grupos",
]
