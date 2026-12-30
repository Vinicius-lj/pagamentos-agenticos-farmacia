"""Supressão primária e complementar para proteger grupos pequenos no backend.

A regra é aplicada exclusivamente no backend, antes de qualquer resposta sair da Lambda.
Grupos com menos de 10 pacientes são ocultados, e grupos adicionais também são ocultados
quando o valor suprimido poderia ser recuperado por subtração a partir do total.
"""

from typing import Any

MINIMO_PACIENTES_VISIVEL = 10

CAMPOS_METRICAS_REGIAO = (
    "pacientes",
    "pctAderentesManual",
    "pctAderentesContinuo",
    "diasSemRemedioManualMes",
    "diasSemRemedioContinuoMes",
)

CAMPOS_INDIVIDUAIS_PROIBIDOS = frozenset(
    {
        "userId",
        "cpf",
        "email",
        "nome",
        "mandateId",
        "sku",
        "pacientesIndividuais",
        "pacienteId",
    }
)


def _ocultar_grupo(regiao: str) -> dict[str, Any]:
    return {
        "regiao": regiao,
        "oculta": True,
        "pacientes": None,
        "pctAderentesManual": None,
        "pctAderentesContinuo": None,
        "diasSemRemedioManualMes": None,
        "diasSemRemedioContinuoMes": None,
    }


def _exibir_grupo(grupo: dict[str, Any]) -> dict[str, Any]:
    return {
        "regiao": grupo["regiao"],
        "oculta": False,
        "pacientes": int(grupo["pacientes"]),
        "pctAderentesManual": grupo.get("pctAderentesManual"),
        "pctAderentesContinuo": grupo.get("pctAderentesContinuo"),
        "diasSemRemedioManualMes": grupo.get("diasSemRemedioManualMes"),
        "diasSemRemedioContinuoMes": grupo.get("diasSemRemedioContinuoMes"),
    }


def proteger_grupos(
    grupos: list[dict[str, Any]],
    minimo: int = MINIMO_PACIENTES_VISIVEL,
) -> list[dict[str, Any]]:
    """Aplica supressão primária (< minimo) e complementar (contra subtração)."""
    ocultos: set[int] = set()

    # Supressão primária: já marcados como ocultos, sem contagem ou abaixo do limiar.
    for indice, grupo in enumerate(grupos):
        pacientes = grupo.get("pacientes")
        if grupo.get("oculta") is True or pacientes is None or pacientes < minimo:
            ocultos.add(indice)

    # Supressão complementar: impede inferir um único grupo oculto (ou soma < minimo)
    # subtraindo os grupos visíveis do total da população.
    def _soma_ocultos_conhecida() -> int:
        return sum(
            int(grupos[i]["pacientes"])
            for i in ocultos
            if grupos[i].get("pacientes") is not None
        )

    def _todos_ocultos_sem_contagem() -> bool:
        return bool(ocultos) and all(grupos[i].get("pacientes") is None for i in ocultos)

    while ocultos:
        visiveis = [i for i in range(len(grupos)) if i not in ocultos]
        if not visiveis:
            break
        precisa_complementar = len(ocultos) < 2 or (
            not _todos_ocultos_sem_contagem() and _soma_ocultos_conhecida() < minimo
        )
        if not precisa_complementar:
            break
        candidato = min(
            visiveis,
            key=lambda i: (int(grupos[i]["pacientes"]), str(grupos[i]["regiao"])),
        )
        ocultos.add(candidato)

    return [
        _ocultar_grupo(str(grupo["regiao"])) if i in ocultos else _exibir_grupo(grupo)
        for i, grupo in enumerate(grupos)
    ]


def encontrar_campos_proibidos(objeto: Any, caminho: str = "") -> list[str]:
    """Percorre um payload JSON e lista qualquer chave individual proibida."""
    encontrados: list[str] = []
    if isinstance(objeto, dict):
        for chave, valor in objeto.items():
            chave_str = str(chave)
            proximo = f"{caminho}.{chave_str}" if caminho else chave_str
            if chave_str in CAMPOS_INDIVIDUAIS_PROIBIDOS:
                encontrados.append(proximo)
            encontrados.extend(encontrar_campos_proibidos(valor, proximo))
    elif isinstance(objeto, list):
        for indice, item in enumerate(objeto):
            encontrados.extend(encontrar_campos_proibidos(item, f"{caminho}[{indice}]"))
    return encontrados
