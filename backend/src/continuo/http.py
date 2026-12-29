"""Leitura e resposta de eventos do API Gateway (HTTP API, formato 2.0)."""

import base64
import json
from typing import Any


def corpo_texto(evento: dict) -> str:
    corpo = evento.get("body") or ""
    if evento.get("isBase64Encoded"):
        return base64.b64decode(corpo).decode()
    return corpo


def cabecalho(evento: dict, nome: str) -> str | None:
    cabecalhos = {k.lower(): v for k, v in (evento.get("headers") or {}).items()}
    return cabecalhos.get(nome.lower())


def responder(status: int, corpo: Any = None, cabecalhos: dict[str, str] | None = None) -> dict:
    resposta: dict[str, Any] = {"statusCode": status, "headers": dict(cabecalhos or {})}
    if corpo is not None:
        resposta["headers"]["content-type"] = "application/json"
        resposta["body"] = json.dumps(corpo, ensure_ascii=False)
    return resposta
