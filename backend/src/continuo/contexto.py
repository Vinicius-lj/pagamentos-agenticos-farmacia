"""Cálculos que apoiam a decisão do agente. Não dependem do modelo."""

# Folga entre a chegada do remédio e o fim do estoque.
MARGEM_DIAS = 1
# Alta de preço, em %, que não justifica esperar.
ALTA_TOLERADA = 15
FOLGA_MINIMA_PARA_ESPERAR = 2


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


def aviso_de_preco_alto(opcoes: list[dict], estoque_dias: int) -> dict:
    """{} ou {"aviso": ...}, quando tudo está caro e ainda dá para esperar com folga.

    Só informa: o agente pode comprar mesmo assim, se houver motivo. Sem isso, o modelo
    recebia os mesmos números e deixava de esperar em boa parte das vezes.
    """
    altas = [o["variacaoPercentual"] for o in opcoes]
    if not altas or None in altas or min(altas) <= ALTA_TOLERADA:
        return {}
    folga = estoque_dias - max(o["prazoEntregaDias"] for o in opcoes) - MARGEM_DIAS
    if folga < FOLGA_MINIMA_PARA_ESPERAR:
        return {}
    return {
        "aviso": f"Todas as opções estão pelo menos {min(altas)}% mais caras que a última compra, e o "
        f"estoque permite esperar até {folga} dias sem faltar remédio. O indicado agora é aguardar."
    }


def variacao_percentual(total_centavos: int, anterior_centavos: int | None) -> int | None:
    if not anterior_centavos:
        return None
    return round((total_centavos - anterior_centavos) * 100 / anterior_centavos)
