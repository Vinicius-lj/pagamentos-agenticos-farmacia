"""Cálculos que apoiam a decisão do agente. Não dependem do modelo."""

# Folga entre a chegada do remédio e o fim do estoque.
MARGEM_DIAS = 1


def dias_de_estoque(comprimidos: int, consumo_diario: int) -> int:
    """Dias completos de tratamento garantidos pelo que há em casa."""
    if consumo_diario <= 0:
        raise ValueError("consumo diário deve ser positivo")
    return max(comprimidos, 0) // consumo_diario


def chega_a_tempo(prazo_entrega_dias: int, estoque_dias: int) -> bool:
    return prazo_entrega_dias + MARGEM_DIAS <= estoque_dias


def pode_aguardar(dias: int, estoque_dias: int, prazos_entrega_dias: list[int]) -> bool:
    """Só permite esperar se ainda der para comprar depois da espera.

    Usa o maior prazo entre as opções, porque a mais rápida pode não estar mais disponível.
    """
    if dias < 1 or not prazos_entrega_dias:
        return False
    return chega_a_tempo(max(prazos_entrega_dias), estoque_dias - dias)


def variacao_percentual(total_centavos: int, anterior_centavos: int | None) -> int | None:
    if not anterior_centavos:
        return None
    return round((total_centavos - anterior_centavos) * 100 / anterior_centavos)
