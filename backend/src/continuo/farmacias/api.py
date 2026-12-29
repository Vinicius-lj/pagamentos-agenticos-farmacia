"""Lambda de uma farmácia de referência."""

import os
from functools import lru_cache

import boto3

from continuo.farmacias.loja import Loja
from continuo.farmacias.repositorio import Repositorio
from continuo.http import corpo_texto, responder


@lru_cache(maxsize=1)
def _loja() -> Loja:
    return Loja(os.environ["LOJA_ID"], Repositorio(boto3.resource("dynamodb").Table(os.environ["TABELA"])))


def atender(evento: dict, loja: Loja) -> dict:
    parametros = evento.get("pathParameters") or {}
    match evento["routeKey"]:
        case "GET /ofertas/{sku}":
            return loja.ofertar(parametros["sku"])
        case "GET /pedidos/{referencia}":
            return loja.consultar(parametros["referencia"])
        case "POST /pedidos":
            return loja.pedir(corpo_texto(evento))
        case "POST /pedidos/{referencia}/pagamento":
            return loja.confirmar(parametros["referencia"], corpo_texto(evento))
    return responder(404, {"erro": "rota_desconhecida"})


def handler(evento, contexto):
    return atender(evento, _loja())
