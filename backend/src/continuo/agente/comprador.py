"""Execução de um ciclo pelo Agente Comprador."""

import json
import logging
import uuid
from typing import Any

from strands import Agent
from strands.hooks import BeforeToolCallEvent
from strands.tools.executors import SequentialToolExecutor
from strands.tools.mcp import MCPClient

from continuo.agente.instrucoes import INSTRUCOES, PEDIDO

log = logging.getLogger(__name__)

MAX_RODADAS = 12
MOTIVO_PADRAO = "Não foi possível concluir a escolha automaticamente. Veja as opções e decida."


def _erro_da_ferramenta(resultado: dict) -> str | None:
    for bloco in resultado.get("content", []):
        try:
            return json.loads(bloco["text"]).get("erro")
        except (KeyError, ValueError, AttributeError):
            continue
    return None


def executar_ciclo(mcp: MCPClient, modelo: Any) -> dict:
    """Roda o agente e garante que o ciclo termine com uma decisão registrada."""
    chamadas: list[str] = []

    def anotar(evento: BeforeToolCallEvent) -> None:
        chamadas.append(evento.tool_use["name"])

    with mcp:
        try:
            agente = Agent(
                model=modelo,
                tools=mcp.list_tools_sync(),
                system_prompt=INSTRUCOES,
                # Uma ação por vez: duas decisões simultâneas não fazem sentido.
                tool_executor=SequentialToolExecutor(),
                callback_handler=None,
                hooks=[anotar],
            )
            agente(PEDIDO, limits={"turns": MAX_RODADAS})
        except Exception as erro:
            log.error("o agente parou antes de decidir: %s", type(erro).__name__)

        # O servidor sabe se houve decisão. Se houve, ele recusa esta chamada.
        resultado = mcp.call_tool_sync(
            str(uuid.uuid4()), "devolver_ao_usuario", {"motivo": MOTIVO_PADRAO}
        )
    decidiu = _erro_da_ferramenta(resultado) == "CICLO_ENCERRADO"
    if not decidiu and resultado["status"] != "success":
        raise RuntimeError("o ciclo terminou sem decisão registrada")
    return {"decididoPeloAgente": decidiu, "chamadas": chamadas}
