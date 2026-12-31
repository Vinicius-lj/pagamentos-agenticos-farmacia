"""Simulação pareada do KPI do Contínuo (regra em código, sem uso de LLM).

Alteração do cenário base (registrada de forma transparente):
- Na primeira execução, o cenário base (50% pontual, 30% atraso curto, 20% abandono)
  justificava a taxa de abandono de 20% como "abaixo dos 30,8% de baixa adesão"
  (Tavares et al., 2016 / PNAUM). Essa justificativa estava errada: ela comparava
  a proporção do perfil de abandono com o benchmark, enquanto a não adesão manual
  *medida* (quem ficou com menos de 80% dos dias cobertos) chegou a 48,43%.
- Após ver esse resultado, o cenário base foi trocado para 72% pontual, 16% atraso
  curto e 12% abandono por semanas, de modo que a não adesão manual medida fique
  em até 30,8%. O cenário anterior (50/30/20) permanece visível em `sensibilidade`.
- Também foram adicionadas fricções ao Contínuo (revogação, desistência e falha
  de entrega) como hipóteses documentadas.
- Nada foi ajustado para tornar o saldo anual da operadora positivo.
"""

import random
import statistics
from dataclasses import dataclass
from typing import Any

from continuo.indicadores.privacidade import MINIMO_PACIENTES_VISIVEL, proteger_grupos
from continuo.indicadores.viabilidade import (
    PremissasViabilidade,
    calcular_estimativa_viabilidade,
)

HORIZONTE_DIAS = 180
DIAS_POR_MES = 30
TOTAL_MESES = HORIZONTE_DIAS // DIAS_POR_MES
LIMIAR_ADESAO_DIAS = int(HORIZONTE_DIAS * 0.80)  # 144 de 180 dias (80%)
SEEDS_PADRAO: tuple[int, ...] = tuple(range(1, 31))

# Coorte fixa: soma = 100. Norte (4) dispara supressão primária (< 10), e como é
# o único grupo < 10, Centro-Oeste (10) é ocultado por supressão complementar.
# Essas contagens NÃO são incluídas nos JSONs exportados nem na resposta da API.
DISTRIBUICAO_REGIOES: tuple[tuple[str, int], ...] = (
    ("Sudeste", 48),
    ("Nordeste", 24),
    ("Sul", 14),
    ("Centro-Oeste", 10),
    ("Norte", 4),
)

NOTA_ALTERACAO_BASE = (
    "O cenário base foi alterado após ver os resultados da primeira execução, "
    "porque a justificativa original estava errada: ela comparava a proporção do "
    "perfil de abandono (20%) com o benchmark de 30,8% de baixa adesão (Tavares et al., "
    "2016 / PNAUM), mas a não adesão manual medida (pacientes com menos de 80% dos dias "
    "cobertos) chegou a 48,43%. No novo cenário base (72% pontual, 16% atraso curto, "
    "12% abandono), a não adesão manual medida fica em até 30,8%. O cenário anterior "
    "(50/30/20) foi mantido visível na tabela de sensibilidade."
)

JUSTIFICATIVA_ABANDONO = (
    "No novo cenário base (72% pontual, 16% atraso curto, 12% abandono por 14 a 42 dias "
    "após zerar), a calibração mira manter a não adesão manual medida (soma de atrasos e "
    "abandonos que deixam o paciente abaixo de 80% de cobertura) em até 30,8% "
    "(Tavares et al., 2016 / PNAUM). No Contínuo, foram incluídas fricções documentadas: "
    "revogação (8% em 6 meses, voltando ao comportamento manual), desistência (5% em 6 meses, "
    "hiato de 30 a 90 dias) e falha de entrega (4% dos pedidos, reentrega em 3 a 7 dias)."
)

DESCRICAO_COMPRA_PROPRIA = (
    "Quando o paciente recusa a exceção acima do limite (ou não há oferta dentro do limite "
    "e ele não aprova), ele pode comprar por conta própria seguindo o seu perfil manual "
    "(pontual, atraso curto ou abandono), sem o limite de preço do mandato."
)

LIMITACOES_SIMULACAO: tuple[str, ...] = (
    "A estimativa financeira anualiza para 12 meses uma diferença de adesão medida em 6 meses (180 dias).",
    "Os dias sem remédio no Contínuo crescem ao longo dos meses (do Mês 1 ao Mês 6) conforme acumulam revogações e desistências, o que pode reduzir o ganho em horizontes maiores.",
    "A simulação mede disponibilidade e posse do remédio em casa, não se o paciente efetivamente tomou o comprimido.",
    "A adesão manual medida decorre diretamente das proporções de perfil escolhidas (72% pontual, 16% atraso curto, 12% abandono) e dos intervalos de atraso assumidos.",
)


def _fmt_pt(valor: float, casas: int = 2) -> str:
    return f"{valor:.{casas}f}".replace(".", ",")


@dataclass(frozen=True)
class PacienteCoorte:
    indice: int
    regiao: str
    consumo_diario: int
    caixa_comprimidos: int
    estoque_inicial: int


@dataclass(frozen=True)
class ConfigCenario:
    id: str
    titulo: str
    descricao: str
    desfavoravel_ao_continuo: bool
    prop_pontual: float
    prop_atraso_curto: float
    prop_abandono: float
    limite_por_compra_centavos: int = 4500
    multiplicador_preco: float = 1.0
    prob_falta_alfa: float = 0.08
    prob_falta_beta: float = 0.10
    acrescimo_prazo_dias: int = 0
    prob_aprovar_excecao: float = 0.70
    atraso_aprovacao_min: int = 1
    atraso_aprovacao_max: int = 4
    prob_revogacao_6m: float = 0.08
    prob_desistencia_6m: float = 0.05
    prob_falha_entrega: float = 0.04


CENARIOS_PADRAO: tuple[ConfigCenario, ...] = (
    ConfigCenario(
        id="base",
        titulo="Base (não adesão manual ≤ 30,8%)",
        descricao=(
            "72% pontual, 16% atraso curto, 12% abandono por semanas; limite R$ 45,00; "
            "Contínuo com 8% revogação, 5% desistência e 4% falha de entrega."
        ),
        desfavoravel_ao_continuo=False,
        prop_pontual=0.72,
        prop_atraso_curto=0.16,
        prop_abandono=0.12,
    ),
    ConfigCenario(
        id="base_anterior",
        titulo="Base anterior (50/30/20 — não adesão > 30,8%)",
        descricao=(
            "Cenário original preservado para transparência: 50% pontual, 30% atraso curto, "
            "20% abandono por semanas (com as mesmas fricções no Contínuo)."
        ),
        desfavoravel_ao_continuo=False,
        prop_pontual=0.50,
        prop_atraso_curto=0.30,
        prop_abandono=0.20,
    ),
    ConfigCenario(
        id="manual_aderente",
        titulo="Manual já aderente",
        descricao="85% pontual, 10% atraso curto, 5% abandono por semanas.",
        desfavoravel_ao_continuo=True,
        prop_pontual=0.85,
        prop_atraso_curto=0.10,
        prop_abandono=0.05,
    ),
    ConfigCenario(
        id="limite_apertado_preco_alto",
        titulo="Limite apertado e preços altos",
        descricao="Limite R$ 40,00, preços +12%, aprovação de exceção cai para 40% (2–6 dias).",
        desfavoravel_ao_continuo=True,
        prop_pontual=0.72,
        prop_atraso_curto=0.16,
        prop_abandono=0.12,
        limite_por_compra_centavos=4000,
        multiplicador_preco=1.12,
        prob_aprovar_excecao=0.40,
        atraso_aprovacao_min=2,
        atraso_aprovacao_max=6,
    ),
    ConfigCenario(
        id="faltas_e_entrega_lenta",
        titulo="Faltas frequentes e entrega lenta",
        descricao="30% de falta em ambas as farmácias e +2 dias no prazo de entrega.",
        desfavoravel_ao_continuo=True,
        prop_pontual=0.72,
        prop_atraso_curto=0.16,
        prop_abandono=0.12,
        prob_falta_alfa=0.30,
        prob_falta_beta=0.30,
        acrescimo_prazo_dias=2,
    ),
    ConfigCenario(
        id="continuo_mais_friccao",
        titulo="Contínuo com mais fricção",
        descricao="15% revogação, 10% desistência e 10% falha de entrega no Contínuo.",
        desfavoravel_ao_continuo=True,
        prop_pontual=0.72,
        prop_atraso_curto=0.16,
        prop_abandono=0.12,
        prob_revogacao_6m=0.15,
        prob_desistencia_6m=0.10,
        prob_falha_entrega=0.10,
    ),
)


def construir_coorte_fixa() -> tuple[PacienteCoorte, ...]:
    """Cria sempre a mesma coorte de 100 pacientes, independente da seed."""
    pacientes: list[PacienteCoorte] = []
    indice = 0
    for regiao, quantidade in DISTRIBUICAO_REGIOES:
        for _ in range(quantidade):
            pacientes.append(
                PacienteCoorte(
                    indice=indice,
                    regiao=regiao,
                    consumo_diario=1,
                    caixa_comprimidos=30,
                    estoque_inicial=5 + (indice * 7) % 21,
                )
            )
            indice += 1
    return tuple(pacientes)


def _gerar_ofertas_mercado(
    rng: random.Random,
    cenario: ConfigCenario,
) -> list[tuple[dict[str, Any], dict[str, Any]]]:
    """Gera a sequência diária de ofertas compartilhada entre manual e Contínuo."""
    ofertas: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for _ in range(HORIZONTE_DIAS):
        choque = rng.uniform(1.18, 1.30) if rng.random() < 0.10 else 1.0
        fator_alfa = rng.uniform(0.90, 1.25) * cenario.multiplicador_preco * choque
        fator_beta = rng.uniform(0.92, 1.28) * cenario.multiplicador_preco * choque

        alfa = {
            "farmacia": "farmacia-alfa",
            "disponivel": rng.random() >= cenario.prob_falta_alfa,
            "total_centavos": round(3200 * fator_alfa) + 600,
            "prazo_dias": rng.randint(2, 4) + cenario.acrescimo_prazo_dias,
        }
        beta = {
            "farmacia": "farmacia-beta",
            "disponivel": rng.random() >= cenario.prob_falta_beta,
            "total_centavos": round(3400 * fator_beta) + 700,
            "prazo_dias": rng.randint(1, 2) + cenario.acrescimo_prazo_dias,
        }
        ofertas.append((alfa, beta))
    return ofertas


def _sortear_perfil_manual(rng: random.Random, cenario: ConfigCenario) -> str:
    valor = rng.random()
    if valor < cenario.prop_pontual:
        return "pontual"
    if valor < cenario.prop_pontual + cenario.prop_atraso_curto:
        return "atraso_curto"
    return "abandono"


def _passo_compra_manual(
    *,
    estoque: int,
    dia: int,
    perfil: str,
    gatilho_pontual: int,
    ofertas_dia: tuple[dict[str, Any], dict[str, Any]],
    rng: random.Random,
    esqueceu_neste_ciclo: bool | None,
    dia_recompra_agendado: int | None,
) -> tuple[dict[str, Any] | None, bool | None, int | None]:
    """Executa uma decisão de recompra segundo o perfil manual do paciente."""
    quer_comprar = False
    if perfil == "pontual":
        if estoque <= gatilho_pontual:
            if esqueceu_neste_ciclo is None:
                esqueceu_neste_ciclo = rng.random() < 0.15
            if not esqueceu_neste_ciclo:
                quer_comprar = True
            elif estoque == 0:
                if dia_recompra_agendado is None:
                    dia_recompra_agendado = dia + rng.randint(1, 2)
                quer_comprar = dia >= dia_recompra_agendado
    elif perfil == "atraso_curto":
        if estoque == 0:
            if dia_recompra_agendado is None:
                dia_recompra_agendado = dia + rng.randint(3, 10)
            quer_comprar = dia >= dia_recompra_agendado
    else:  # abandono por semanas
        if estoque == 0:
            if dia_recompra_agendado is None:
                dia_recompra_agendado = dia + rng.randint(14, 42)
            quer_comprar = dia >= dia_recompra_agendado

    if quer_comprar:
        alfa, beta = ofertas_dia
        # Compra na farmácia habitual (Alfa); cai para Beta se faltar.
        escolhida = alfa if alfa["disponivel"] else (beta if beta["disponivel"] else None)
        if escolhida is not None:
            return escolhida, None, None

    return None, esqueceu_neste_ciclo, dia_recompra_agendado


def _simular_paciente_manual(
    paciente: PacienteCoorte,
    ofertas_mercado: list[tuple[dict[str, Any], dict[str, Any]]],
    rng: random.Random,
    perfil: str,
    gatilho_pontual: int,
) -> dict[str, Any]:
    estoque = paciente.estoque_inicial
    chegada_pedido: int | None = None
    dias_com_remedio = 0
    dias_sem_por_mes = [0] * TOTAL_MESES
    compras_qtd = 0
    gasto_centavos = 0
    comprimidos_entregues = 0
    comprimidos_consumidos = 0

    esqueceu_neste_ciclo: bool | None = None
    dia_recompra_agendado: int | None = None

    for dia in range(HORIZONTE_DIAS):
        if chegada_pedido is not None and dia >= chegada_pedido:
            estoque += paciente.caixa_comprimidos
            comprimidos_entregues += paciente.caixa_comprimidos
            chegada_pedido = None
            esqueceu_neste_ciclo = None
            dia_recompra_agendado = None

        if chegada_pedido is None:
            escolhida, esqueceu_neste_ciclo, dia_recompra_agendado = _passo_compra_manual(
                estoque=estoque,
                dia=dia,
                perfil=perfil,
                gatilho_pontual=gatilho_pontual,
                ofertas_dia=ofertas_mercado[dia],
                rng=rng,
                esqueceu_neste_ciclo=esqueceu_neste_ciclo,
                dia_recompra_agendado=dia_recompra_agendado,
            )
            if escolhida is not None:
                chegada_pedido = dia + escolhida["prazo_dias"]
                compras_qtd += 1
                gasto_centavos += escolhida["total_centavos"]

        if estoque >= paciente.consumo_diario:
            estoque -= paciente.consumo_diario
            comprimidos_consumidos += paciente.consumo_diario
            dias_com_remedio += 1
        else:
            dias_sem_por_mes[dia // DIAS_POR_MES] += 1

    return {
        "aderente80": dias_com_remedio >= LIMIAR_ADESAO_DIAS,
        "dias_sem_total": HORIZONTE_DIAS - dias_com_remedio,
        "dias_sem_por_mes": dias_sem_por_mes,
        "compras": compras_qtd,
        "gasto_centavos": gasto_centavos,
        "estoque_inicial": paciente.estoque_inicial,
        "estoque_final": estoque,
        "em_transito": 1 if chegada_pedido is not None else 0,
        "comprimidos_entregues": comprimidos_entregues,
        "comprimidos_consumidos": comprimidos_consumidos,
    }


def _escolher_oferta_continuo(
    ofertas: list[dict[str, Any]],
    estoque: int,
) -> dict[str, Any]:
    if estoque <= 4:
        return min(ofertas, key=lambda o: (o["prazo_dias"], o["total_centavos"]))
    return min(ofertas, key=lambda o: (o["total_centavos"], o["prazo_dias"]))


def _simular_paciente_continuo(
    paciente: PacienteCoorte,
    ofertas_mercado: list[tuple[dict[str, Any], dict[str, Any]]],
    rng: random.Random,
    cenario: ConfigCenario,
    perfil_manual: str,
    gatilho_pontual: int,
) -> dict[str, Any]:
    estoque = paciente.estoque_inicial
    chegada_pedido: int | None = None
    falhou_entrega = False
    entrega_ja_atrasada = False
    ultimo_dia_compra = -25
    ultima_compra_centavos: int | None = None
    aguardar_ate: int | None = None
    excecao_resposta_dia: int | None = None

    # Fricções documentadas no Contínuo: revogação, desistência e falha de entrega.
    dia_revogacao = (
        rng.randint(1, HORIZONTE_DIAS - 1) if rng.random() < cenario.prob_revogacao_6m else None
    )
    dia_desistencia = (
        rng.randint(1, HORIZONTE_DIAS - 1) if rng.random() < cenario.prob_desistencia_6m else None
    )
    revogado = False
    desistiu = False
    desistencia_ate: int | None = None
    falhas_entrega_qtd = 0

    # Estado manual usado se o paciente revogar ou comprar por conta própria após recusa.
    compra_propria_ativa = False
    compras_proprias_qtd = 0
    esqueceu_neste_ciclo: bool | None = None
    dia_recompra_manual: int | None = None

    dias_com_remedio = 0
    dias_sem_por_mes = [0] * TOTAL_MESES
    compras_qtd = 0
    gasto_centavos = 0
    comprimidos_entregues = 0
    comprimidos_consumidos = 0

    for dia in range(HORIZONTE_DIAS):
        if dia_revogacao is not None and dia == dia_revogacao:
            revogado = True
            excecao_resposta_dia = None
            aguardar_ate = None
            compra_propria_ativa = False
        if dia_desistencia is not None and dia == dia_desistencia:
            desistiu = True
            desistencia_ate = dia + rng.randint(30, 90)
            excecao_resposta_dia = None
            aguardar_ate = None
            compra_propria_ativa = False

        # Entrega já paga/em trânsito continua chegando mesmo após revogação/desistência.
        if chegada_pedido is not None and dia >= chegada_pedido:
            if falhou_entrega and not entrega_ja_atrasada:
                entrega_ja_atrasada = True
                falhas_entrega_qtd += 1
                chegada_pedido = dia + rng.randint(3, 7)
            else:
                estoque += paciente.caixa_comprimidos
                comprimidos_entregues += paciente.caixa_comprimidos
                chegada_pedido = None
                falhou_entrega = False
                entrega_ja_atrasada = False
                esqueceu_neste_ciclo = None
                dia_recompra_manual = None

        em_hiato_desistencia = desistencia_ate is not None and dia < desistencia_ate

        if not em_hiato_desistencia and chegada_pedido is None:
            if revogado:
                escolhida, esqueceu_neste_ciclo, dia_recompra_manual = _passo_compra_manual(
                    estoque=estoque,
                    dia=dia,
                    perfil=perfil_manual,
                    gatilho_pontual=gatilho_pontual,
                    ofertas_dia=ofertas_mercado[dia],
                    rng=rng,
                    esqueceu_neste_ciclo=esqueceu_neste_ciclo,
                    dia_recompra_agendado=dia_recompra_manual,
                )
                if escolhida is not None:
                    chegada_pedido = dia + escolhida["prazo_dias"]
                    falhou_entrega = False
                    entrega_ja_atrasada = False
                    compras_qtd += 1
                    gasto_centavos += escolhida["total_centavos"]
            else:
                comprou_no_continuo = False
                if (dia - ultimo_dia_compra) >= 25:
                    disponiveis = [o for o in ofertas_mercado[dia] if o["disponivel"]]

                    if excecao_resposta_dia is not None:
                        if dia >= excecao_resposta_dia:
                            aprovou = rng.random() < cenario.prob_aprovar_excecao
                            excecao_resposta_dia = None
                            if aprovou:
                                if disponiveis:
                                    escolhida = _escolher_oferta_continuo(disponiveis, estoque)
                                    chegada_pedido = dia + escolhida["prazo_dias"]
                                    falhou_entrega = rng.random() < cenario.prob_falha_entrega
                                    entrega_ja_atrasada = False
                                    ultimo_dia_compra = dia
                                    ultima_compra_centavos = escolhida["total_centavos"]
                                    compras_qtd += 1
                                    gasto_centavos += escolhida["total_centavos"]
                                    comprou_no_continuo = True
                                    compra_propria_ativa = False
                                    esqueceu_neste_ciclo = None
                                    dia_recompra_manual = None
                            else:
                                aguardar_ate = dia + 3
                                # Sem aprovação acima do limite, paciente pode comprar por conta própria.
                                compra_propria_ativa = True
                    elif aguardar_ate is not None and dia < aguardar_ate:
                        pass
                    elif estoque <= 7:
                        aguardar_ate = None
                        if disponiveis:
                            elegiveis = [
                                o
                                for o in disponiveis
                                if o["total_centavos"] <= cenario.limite_por_compra_centavos
                            ]
                            if not elegiveis:
                                atraso = rng.randint(
                                    cenario.atraso_aprovacao_min,
                                    cenario.atraso_aprovacao_max,
                                )
                                excecao_resposta_dia = dia + atraso
                            else:
                                preco_alto = ultima_compra_centavos is not None and all(
                                    o["total_centavos"] > ultima_compra_centavos * 1.15
                                    for o in elegiveis
                                )
                                tem_folga = estoque >= max(o["prazo_dias"] for o in elegiveis) + 2
                                if preco_alto and tem_folga:
                                    aguardar_ate = dia + 2
                                else:
                                    escolhida = _escolher_oferta_continuo(elegiveis, estoque)
                                    chegada_pedido = dia + escolhida["prazo_dias"]
                                    falhou_entrega = rng.random() < cenario.prob_falha_entrega
                                    entrega_ja_atrasada = False
                                    ultimo_dia_compra = dia
                                    ultima_compra_centavos = escolhida["total_centavos"]
                                    compras_qtd += 1
                                    gasto_centavos += escolhida["total_centavos"]
                                    comprou_no_continuo = True
                                    compra_propria_ativa = False
                                    esqueceu_neste_ciclo = None
                                    dia_recompra_manual = None

                # Se a exceção foi recusada e o Contínuo não comprou hoje, segue perfil manual.
                if not comprou_no_continuo and compra_propria_ativa:
                    escolhida, esqueceu_neste_ciclo, dia_recompra_manual = _passo_compra_manual(
                        estoque=estoque,
                        dia=dia,
                        perfil=perfil_manual,
                        gatilho_pontual=gatilho_pontual,
                        ofertas_dia=ofertas_mercado[dia],
                        rng=rng,
                        esqueceu_neste_ciclo=esqueceu_neste_ciclo,
                        dia_recompra_agendado=dia_recompra_manual,
                    )
                    if escolhida is not None:
                        chegada_pedido = dia + escolhida["prazo_dias"]
                        falhou_entrega = False
                        entrega_ja_atrasada = False
                        compras_qtd += 1
                        compras_proprias_qtd += 1
                        gasto_centavos += escolhida["total_centavos"]
                        compra_propria_ativa = False
                        aguardar_ate = None
                        excecao_resposta_dia = None

        if estoque >= paciente.consumo_diario:
            estoque -= paciente.consumo_diario
            comprimidos_consumidos += paciente.consumo_diario
            dias_com_remedio += 1
        else:
            dias_sem_por_mes[dia // DIAS_POR_MES] += 1

    return {
        "aderente80": dias_com_remedio >= LIMIAR_ADESAO_DIAS,
        "dias_sem_total": HORIZONTE_DIAS - dias_com_remedio,
        "dias_sem_por_mes": dias_sem_por_mes,
        "compras": compras_qtd,
        "gasto_centavos": gasto_centavos,
        "estoque_inicial": paciente.estoque_inicial,
        "estoque_final": estoque,
        "em_transito": 1 if chegada_pedido is not None else 0,
        "comprimidos_entregues": comprimidos_entregues,
        "comprimidos_consumidos": comprimidos_consumidos,
        "revogou": int(revogado),
        "desistiu": int(desistiu),
        "falhas_entrega": falhas_entrega_qtd,
        "compras_proprias": compras_proprias_qtd,
    }


def _resumir_faixa(valores: list[float], casas: int = 2) -> dict[str, float]:
    return {
        "media": round(statistics.fmean(valores), casas),
        "minimo": round(min(valores), casas),
        "maximo": round(max(valores), casas),
    }


def simular_cenario(
    cenario: ConfigCenario,
    *,
    coorte: tuple[PacienteCoorte, ...] | None = None,
    seeds: tuple[int, ...] = SEEDS_PADRAO,
) -> dict[str, Any]:
    """Executa um cenário nas seeds informadas e retorna estatísticas agregadas."""
    pacientes = coorte if coorte is not None else construir_coorte_fixa()
    n_pacientes = len(pacientes)

    pct_aderentes_manual_seeds: list[float] = []
    pct_aderentes_continuo_seeds: list[float] = []
    dias_sem_manual_mes_seeds: list[float] = []
    dias_sem_continuo_mes_seeds: list[float] = []
    gasto_manual_compra_seeds: list[float] = []
    gasto_continuo_compra_seeds: list[float] = []
    gasto_total_pac_manual_seeds: list[float] = []
    gasto_total_pac_continuo_seeds: list[float] = []
    total_compras_manual_seeds: list[float] = []
    total_compras_continuo_seeds: list[float] = []

    est_final_manual_seeds: list[float] = []
    est_final_continuo_seeds: list[float] = []
    em_transito_manual_seeds: list[float] = []
    em_transito_continuo_seeds: list[float] = []
    entregues_manual_seeds: list[float] = []
    entregues_continuo_seeds: list[float] = []
    consumidos_manual_seeds: list[float] = []
    consumidos_continuo_seeds: list[float] = []
    revogacoes_seeds: list[float] = []
    desistencias_seeds: list[float] = []
    falhas_entrega_seeds: list[float] = []

    manual_mensal = [[] for _ in range(TOTAL_MESES)]
    continuo_mensal = [[] for _ in range(TOTAL_MESES)]

    nomes_regioes = [regiao for regiao, _ in DISTRIBUICAO_REGIOES]
    regioes_contagem = {regiao: 0 for regiao in nomes_regioes}
    for p in pacientes:
        regioes_contagem[p.regiao] += 1
    regioes_acum = {
        regiao: {
            "ader_manual": [],
            "ader_continuo": [],
            "dias_manual": [],
            "dias_continuo": [],
        }
        for regiao in nomes_regioes
    }

    estoque_inicial_medio = round(
        statistics.fmean(p.estoque_inicial for p in pacientes),
        2,
    )

    for seed in seeds:
        rng_mercado = random.Random(f"{cenario.id}:mercado:{seed}")
        rng_perfis = random.Random(f"{cenario.id}:perfis:{seed}")
        rng_manual = random.Random(f"{cenario.id}:manual:{seed}")
        rng_continuo = random.Random(f"{cenario.id}:continuo:{seed}")

        ofertas = _gerar_ofertas_mercado(rng_mercado, cenario)

        ader_m = ader_c = 0
        dias_m = dias_c = 0
        compras_m = compras_c = 0
        gasto_m = gasto_c = 0
        est_fim_m = est_fim_c = 0
        transito_m = transito_c = 0
        entregues_m = entregues_c = 0
        consumidos_m = consumidos_c = 0
        revog_c = desist_c = falhas_c = 0
        mes_m = [0] * TOTAL_MESES
        mes_c = [0] * TOTAL_MESES

        reg_seed = {
            regiao: {"ader_m": 0, "ader_c": 0, "dias_m": 0, "dias_c": 0}
            for regiao in nomes_regioes
        }

        for p in pacientes:
            perfil = _sortear_perfil_manual(rng_perfis, cenario)
            gatilho = rng_perfis.randint(2, 5)

            res_m = _simular_paciente_manual(p, ofertas, rng_manual, perfil, gatilho)
            res_c = _simular_paciente_continuo(
                p, ofertas, rng_continuo, cenario, perfil, gatilho
            )

            ader_m += int(res_m["aderente80"])
            ader_c += int(res_c["aderente80"])
            dias_m += res_m["dias_sem_total"]
            dias_c += res_c["dias_sem_total"]
            compras_m += res_m["compras"]
            compras_c += res_c["compras"]
            gasto_m += res_m["gasto_centavos"]
            gasto_c += res_c["gasto_centavos"]
            est_fim_m += res_m["estoque_final"]
            est_fim_c += res_c["estoque_final"]
            transito_m += res_m["em_transito"]
            transito_c += res_c["em_transito"]
            entregues_m += res_m["comprimidos_entregues"]
            entregues_c += res_c["comprimidos_entregues"]
            consumidos_m += res_m["comprimidos_consumidos"]
            consumidos_c += res_c["comprimidos_consumidos"]
            revog_c += res_c["revogou"]
            desist_c += res_c["desistiu"]
            falhas_c += res_c["falhas_entrega"]

            for m in range(TOTAL_MESES):
                mes_m[m] += res_m["dias_sem_por_mes"][m]
                mes_c[m] += res_c["dias_sem_por_mes"][m]

            rs = reg_seed[p.regiao]
            rs["ader_m"] += int(res_m["aderente80"])
            rs["ader_c"] += int(res_c["aderente80"])
            rs["dias_m"] += res_m["dias_sem_total"]
            rs["dias_c"] += res_c["dias_sem_total"]

        pct_aderentes_manual_seeds.append(100.0 * ader_m / n_pacientes)
        pct_aderentes_continuo_seeds.append(100.0 * ader_c / n_pacientes)
        dias_sem_manual_mes_seeds.append((dias_m / n_pacientes) / TOTAL_MESES)
        dias_sem_continuo_mes_seeds.append((dias_c / n_pacientes) / TOTAL_MESES)
        gasto_manual_compra_seeds.append(gasto_m / compras_m if compras_m else 0.0)
        gasto_continuo_compra_seeds.append(gasto_c / compras_c if compras_c else 0.0)
        gasto_total_pac_manual_seeds.append(gasto_m / n_pacientes)
        gasto_total_pac_continuo_seeds.append(gasto_c / n_pacientes)
        total_compras_manual_seeds.append(float(compras_m))
        total_compras_continuo_seeds.append(float(compras_c))

        est_final_manual_seeds.append(est_fim_m / n_pacientes)
        est_final_continuo_seeds.append(est_fim_c / n_pacientes)
        em_transito_manual_seeds.append(float(transito_m))
        em_transito_continuo_seeds.append(float(transito_c))
        entregues_manual_seeds.append(entregues_m / n_pacientes)
        entregues_continuo_seeds.append(entregues_c / n_pacientes)
        consumidos_manual_seeds.append(consumidos_m / n_pacientes)
        consumidos_continuo_seeds.append(consumidos_c / n_pacientes)
        revogacoes_seeds.append(float(revog_c))
        desistencias_seeds.append(float(desist_c))
        falhas_entrega_seeds.append(float(falhas_c))

        for m in range(TOTAL_MESES):
            manual_mensal[m].append(mes_m[m] / n_pacientes)
            continuo_mensal[m].append(mes_c[m] / n_pacientes)

        for regiao in nomes_regioes:
            qtd = regioes_contagem[regiao]
            if qtd > 0:
                rs = reg_seed[regiao]
                regioes_acum[regiao]["ader_manual"].append(100.0 * rs["ader_m"] / qtd)
                regioes_acum[regiao]["ader_continuo"].append(100.0 * rs["ader_c"] / qtd)
                regioes_acum[regiao]["dias_manual"].append((rs["dias_m"] / qtd) / TOTAL_MESES)
                regioes_acum[regiao]["dias_continuo"].append((rs["dias_c"] / qtd) / TOTAL_MESES)

    evolucao_mensal = [
        {
            "mes": f"Mês {m + 1}",
            "diasSemRemedioManual": round(statistics.fmean(manual_mensal[m]), 2),
            "diasSemRemedioContinuo": round(statistics.fmean(continuo_mensal[m]), 2),
        }
        for m in range(TOTAL_MESES)
    ]

    regioes_brutas = [
        {
            "regiao": regiao,
            "pacientes": regioes_contagem[regiao],
            "pctAderentesManual": round(statistics.fmean(regioes_acum[regiao]["ader_manual"]), 2),
            "pctAderentesContinuo": round(statistics.fmean(regioes_acum[regiao]["ader_continuo"]), 2),
            "diasSemRemedioManualMes": round(statistics.fmean(regioes_acum[regiao]["dias_manual"]), 2),
            "diasSemRemedioContinuoMes": round(statistics.fmean(regioes_acum[regiao]["dias_continuo"]), 2),
        }
        for regiao in nomes_regioes
        if regioes_contagem[regiao] > 0
    ]

    return {
        "id": cenario.id,
        "titulo": cenario.titulo,
        "descricao": cenario.descricao,
        "desfavoravelAoContinuo": cenario.desfavoravel_ao_continuo,
        "parametros": {
            "propPontual": cenario.prop_pontual,
            "propAtrasoCurto": cenario.prop_atraso_curto,
            "propAbandono": cenario.prop_abandono,
            "limitePorCompraCentavos": cenario.limite_por_compra_centavos,
            "multiplicadorPreco": cenario.multiplicador_preco,
            "probFaltaAlfa": cenario.prob_falta_alfa,
            "probFaltaBeta": cenario.prob_falta_beta,
            "acrescimoPrazoDias": cenario.acrescimo_prazo_dias,
            "probAprovarExcecao": cenario.prob_aprovar_excecao,
            "atrasoAprovacaoMin": cenario.atraso_aprovacao_min,
            "atrasoAprovacaoMax": cenario.atraso_aprovacao_max,
            "probRevogacao6m": cenario.prob_revogacao_6m,
            "probDesistencia6m": cenario.prob_desistencia_6m,
            "probFalhaEntrega": cenario.prob_falha_entrega,
        },
        "pctAderentesManual": _resumir_faixa(pct_aderentes_manual_seeds, 2),
        "pctAderentesContinuo": _resumir_faixa(pct_aderentes_continuo_seeds, 2),
        "diasSemRemedioManualMes": _resumir_faixa(dias_sem_manual_mes_seeds, 2),
        "diasSemRemedioContinuoMes": _resumir_faixa(dias_sem_continuo_mes_seeds, 2),
        "gastoMedioManualCentavos": _resumir_faixa(gasto_manual_compra_seeds, 0),
        "gastoMedioContinuoCentavos": _resumir_faixa(gasto_continuo_compra_seeds, 0),
        "gastoTotalPacienteManualCentavos": _resumir_faixa(gasto_total_pac_manual_seeds, 0),
        "gastoTotalPacienteContinuoCentavos": _resumir_faixa(gasto_total_pac_continuo_seeds, 0),
        "totalComprasManualMedia": round(statistics.fmean(total_compras_manual_seeds), 1),
        "totalComprasContinuoMedia": round(statistics.fmean(total_compras_continuo_seeds), 1),
        "estoqueInicialMedioComprimidos": estoque_inicial_medio,
        "estoqueFinalMedioManualComprimidos": round(statistics.fmean(est_final_manual_seeds), 2),
        "estoqueFinalMedioContinuoComprimidos": round(statistics.fmean(est_final_continuo_seeds), 2),
        "pedidosEmTransitoFimManualMedia": round(statistics.fmean(em_transito_manual_seeds), 2),
        "pedidosEmTransitoFimContinuoMedia": round(statistics.fmean(em_transito_continuo_seeds), 2),
        "comprimidosEntreguesMedioManual": round(statistics.fmean(entregues_manual_seeds), 2),
        "comprimidosEntreguesMedioContinuo": round(statistics.fmean(entregues_continuo_seeds), 2),
        "comprimidosConsumidosMedioManual": round(statistics.fmean(consumidos_manual_seeds), 2),
        "comprimidosConsumidosMedioContinuo": round(statistics.fmean(consumidos_continuo_seeds), 2),
        "revogacoesContinuoMedia": round(statistics.fmean(revogacoes_seeds), 2),
        "desistenciasContinuoMedia": round(statistics.fmean(desistencias_seeds), 2),
        "falhasEntregaContinuoMedia": round(statistics.fmean(falhas_entrega_seeds), 2),
        "evolucaoMensal": evolucao_mensal,
        "regioesBrutas": regioes_brutas,
    }


def gerar_resultado_completo(
    *,
    seeds: tuple[int, ...] = SEEDS_PADRAO,
    premissas: PremissasViabilidade | None = None,
) -> dict[str, Any]:
    """Gera o payload completo da simulação sem expor contagens/métricas de grupos ocultos."""
    coorte = construir_coorte_fixa()
    premissas_efetivas = premissas or PremissasViabilidade()

    resultados_cenarios = [
        simular_cenario(cenario, coorte=coorte, seeds=seeds)
        for cenario in CENARIOS_PADRAO
    ]
    base = resultados_cenarios[0]
    regioes_protegidas = proteger_grupos(base["regioesBrutas"])

    estimativa_padrao = calcular_estimativa_viabilidade(
        pacientes=premissas_efetivas.pacientes,
        pct_aderentes_continuo=base["pctAderentesContinuo"]["media"],
        pct_aderentes_manual=base["pctAderentesManual"]["media"],
        mensalidade_reais=premissas_efetivas.mensalidadeReais,
        custo_internacao_reais=premissas_efetivas.custoInternacaoReais,
        taxa_internacao_anual=premissas_efetivas.taxaInternacaoAnual,
        reducao_esperada=premissas_efetivas.reducaoEsperada,
    )

    sensibilidade = []
    for item in resultados_cenarios:
        viab_cenario = calcular_estimativa_viabilidade(
            pacientes=premissas_efetivas.pacientes,
            pct_aderentes_continuo=item["pctAderentesContinuo"]["media"],
            pct_aderentes_manual=item["pctAderentesManual"]["media"],
            mensalidade_reais=premissas_efetivas.mensalidadeReais,
            custo_internacao_reais=premissas_efetivas.custoInternacaoReais,
            taxa_internacao_anual=premissas_efetivas.taxaInternacaoAnual,
            reducao_esperada=premissas_efetivas.reducaoEsperada,
        )
        sensibilidade.append(
            {
                "id": item["id"],
                "titulo": item["titulo"],
                "descricao": item["descricao"],
                "desfavoravelAoContinuo": item["desfavoravelAoContinuo"],
                "parametros": item["parametros"],
                "pctAderentesManual": item["pctAderentesManual"],
                "pctAderentesContinuo": item["pctAderentesContinuo"],
                "diasSemRemedioManualMes": item["diasSemRemedioManualMes"],
                "diasSemRemedioContinuoMes": item["diasSemRemedioContinuoMes"],
                "gastoMedioManualCentavos": item["gastoMedioManualCentavos"],
                "gastoMedioContinuoCentavos": item["gastoMedioContinuoCentavos"],
                "gastoTotalPacienteManualCentavos": item["gastoTotalPacienteManualCentavos"],
                "gastoTotalPacienteContinuoCentavos": item["gastoTotalPacienteContinuoCentavos"],
                "viabilidadePadrao": viab_cenario,
            }
        )

    explicacao_compras = (
        f"Em 180 dias, cada paciente consome no máximo 180 comprimidos (6 caixas de 30). "
        f"No Contínuo, os pedidos somam em média {_fmt_pt(base['totalComprasContinuoMedia'], 1)} compras "
        f"por 100 pacientes porque o gatilho de recompra dispara com ≤ 7 dias de estoque: "
        f"em média {_fmt_pt(base['estoqueFinalMedioContinuoComprimidos'])} comprimidos sobram em casa "
        f"ao fim do dia 180 e {_fmt_pt(base['pedidosEmTransitoFimContinuoMedia'])} pedidos seguem em trânsito "
        f"(partindo de {_fmt_pt(base['estoqueInicialMedioComprimidos'])} comprimidos iniciais, "
        f"{_fmt_pt(base['comprimidosEntreguesMedioContinuo'])} entregues e "
        f"{_fmt_pt(base['comprimidosConsumidosMedioContinuo'])} consumidos por paciente). "
        f"No manual, sobram {_fmt_pt(base['estoqueFinalMedioManualComprimidos'])} comprimidos e "
        f"{_fmt_pt(base['pedidosEmTransitoFimManualMedia'])} pedidos em trânsito."
    )

    return {
        "periodoTexto": "6 meses (180 dias · 30 seeds)",
        "dadosSimulados": True,
        "usaLlm": False,
        "metodoNota": (
            "Simulação pareada com regra determinística em código, sem uso de LLM. "
            "A coorte de 100 pacientes é fixa; as 30 seeds variam apenas comportamento e mercado."
        ),
        "populacaoSimulada": len(coorte),
        "horizonteDias": HORIZONTE_DIAS,
        "totalMeses": TOTAL_MESES,
        "quantidadeSeeds": len(seeds),
        "limiarAdesaoPercentual": 80,
        "minimoPacientesVisivel": MINIMO_PACIENTES_VISIVEL,
        "totalCompras": round(base["totalComprasContinuoMedia"]),
        "totalComprasManualMedia": base["totalComprasManualMedia"],
        "totalComprasContinuoMedia": base["totalComprasContinuoMedia"],
        "pctAderentesManual": base["pctAderentesManual"],
        "pctAderentesContinuo": base["pctAderentesContinuo"],
        "diasSemRemedioManualMes": base["diasSemRemedioManualMes"],
        "diasSemRemedioContinuoMes": base["diasSemRemedioContinuoMes"],
        "gastoMedioManualCentavos": base["gastoMedioManualCentavos"],
        "gastoMedioContinuoCentavos": base["gastoMedioContinuoCentavos"],
        "gastoTotalPacienteManualCentavos": base["gastoTotalPacienteManualCentavos"],
        "gastoTotalPacienteContinuoCentavos": base["gastoTotalPacienteContinuoCentavos"],
        "estoqueInicialMedioComprimidos": base["estoqueInicialMedioComprimidos"],
        "estoqueFinalMedioManualComprimidos": base["estoqueFinalMedioManualComprimidos"],
        "estoqueFinalMedioContinuoComprimidos": base["estoqueFinalMedioContinuoComprimidos"],
        "pedidosEmTransitoFimManualMedia": base["pedidosEmTransitoFimManualMedia"],
        "pedidosEmTransitoFimContinuoMedia": base["pedidosEmTransitoFimContinuoMedia"],
        "comprimidosEntreguesMedioManual": base["comprimidosEntreguesMedioManual"],
        "comprimidosEntreguesMedioContinuo": base["comprimidosEntreguesMedioContinuo"],
        "comprimidosConsumidosMedioManual": base["comprimidosConsumidosMedioManual"],
        "comprimidosConsumidosMedioContinuo": base["comprimidosConsumidosMedioContinuo"],
        "revogacoesContinuoMedia": base["revogacoesContinuoMedia"],
        "desistenciasContinuoMedia": base["desistenciasContinuoMedia"],
        "falhasEntregaContinuoMedia": base["falhasEntregaContinuoMedia"],
        "explicacaoCompras": explicacao_compras,
        "limitacoes": list(LIMITACOES_SIMULACAO),
        "evolucaoMensal": base["evolucaoMensal"],
        "regioes": regioes_protegidas,
        "sensibilidade": sensibilidade,
        "hipoteses": {
            "coorteFixa": True,
            "totalRegioes": len(DISTRIBUICAO_REGIOES),
            "regioesOcultas": sum(1 for r in regioes_protegidas if r["oculta"]),
            "notaAlteracaoBase": NOTA_ALTERACAO_BASE,
            "justificativaAbandono": JUSTIFICATIVA_ABANDONO,
            "compraPropriaAposRecusa": True,
            "descricaoCompraPropria": DESCRICAO_COMPRA_PROPRIA,
            "propPontualBase": CENARIOS_PADRAO[0].prop_pontual,
            "propAtrasoCurtoBase": CENARIOS_PADRAO[0].prop_atraso_curto,
            "propAbandonoBase": CENARIOS_PADRAO[0].prop_abandono,
            "diasAbandonoMin": 14,
            "diasAbandonoMax": 42,
            "diasAtrasoCurtoMin": 3,
            "diasAtrasoCurtoMax": 10,
            "intervaloMinimoDias": 25,
            "gatilhoContinuoDias": 7,
            "limitePorCompraCentavosBase": CENARIOS_PADRAO[0].limite_por_compra_centavos,
            "probRevogacao6m": CENARIOS_PADRAO[0].prob_revogacao_6m,
            "probDesistencia6m": CENARIOS_PADRAO[0].prob_desistencia_6m,
            "probFalhaEntrega": CENARIOS_PADRAO[0].prob_falha_entrega,
        },
        "viabilidadePadrao": {
            "ehEstimativa": True,
            "premissas": premissas_efetivas.to_dict(),
            "resultado": estimativa_padrao,
        },
    }
