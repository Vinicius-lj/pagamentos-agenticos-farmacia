"""Chamadas às farmácias, para uso do Serviço de Compras (frente 2)."""

import json
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from typing import Any

from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

_INTEIROS = ("precoCentavos", "freteCentavos", "prazoEntregaDias")


def validar_oferta(sku: str, oferta: object) -> dict | None:
    """Devolve a oferta, ou None se ela não puder ser usada."""
    if not isinstance(oferta, dict) or oferta.get("sku") != sku or oferta.get("disponivel") is not True:
        return None
    if not isinstance(oferta.get("ofertaId"), str):
        return None
    if any(type(oferta.get(campo)) is not int or oferta[campo] < 0 for campo in _INTEIROS):
        return None
    if oferta["precoCentavos"] == 0:
        return None
    try:
        validade = datetime.fromisoformat(oferta["validaAte"].replace("Z", "+00:00"))
    except (KeyError, AttributeError, ValueError):
        return None
    return oferta if validade.tzinfo else None


def consultar_oferta(url_da_farmacia: str, sku: str, limite: float = 5) -> dict | None:
    """Sem resposta ou com resposta fora do formato, o produto conta como indisponível."""
    url = f"{url_da_farmacia.rstrip('/')}/ofertas/{urllib.parse.quote(sku, safe='')}"
    try:
        with urllib.request.urlopen(url, timeout=limite) as resposta:
            return validar_oferta(sku, json.loads(resposta.read()))
    except (OSError, ValueError):
        return None


class PedidoIncerto(Exception):
    """A farmácia não respondeu. O pedido pode ou não ter mudado: consulte antes de decidir."""


class Pedidos:
    """Pedidos em uma farmácia, com chamadas assinadas pelo papel da Lambda.

    Cada método devolve o status HTTP e o corpo. Repetir a mesma chamada é seguro.
    """

    def __init__(self, url_da_farmacia: str, sessao: Any, regiao: str = "us-east-1", limite: float = 5):
        self._url = url_da_farmacia.rstrip("/")
        self._sessao = sessao
        self._regiao = regiao
        self._limite = limite

    def criar(self, referencia: str, oferta_id: str) -> tuple[int, dict]:
        return self._chamar("POST", "/pedidos", {"referencia": referencia, "ofertaId": oferta_id})

    def informar_pagamento(self, referencia: str, oferta_id: str, transacao: str) -> tuple[int, dict]:
        """Só chame depois que a transação estiver confirmada na testnet."""
        corpo = {"ofertaId": oferta_id, "transacao": transacao.lower()}
        return self._chamar("POST", f"/pedidos/{referencia}/pagamento", corpo)

    def consultar(self, referencia: str) -> tuple[int, dict]:
        return self._chamar("GET", f"/pedidos/{referencia}")

    def _chamar(self, metodo: str, caminho: str, corpo: dict | None = None) -> tuple[int, dict]:
        pedido = AWSRequest(
            method=metodo,
            url=self._url + caminho,
            data=json.dumps(corpo) if corpo is not None else None,
            headers={"content-type": "application/json"},
        )
        credenciais = self._sessao.get_credentials().get_frozen_credentials()
        SigV4Auth(credenciais, "execute-api", self._regiao).add_auth(pedido)
        return self._enviar(
            urllib.request.Request(
                pedido.url,
                method=metodo,
                data=pedido.data.encode() if pedido.data else None,
                headers=dict(pedido.headers.items()),
            )
        )

    def _enviar(self, pedido: urllib.request.Request) -> tuple[int, dict]:
        try:
            try:
                with urllib.request.urlopen(pedido, timeout=self._limite) as resposta:
                    status, conteudo = resposta.status, json.loads(resposta.read())
            except urllib.error.HTTPError as erro:
                if erro.code >= 500:
                    raise PedidoIncerto(erro.code) from erro
                status, conteudo = erro.code, json.loads(erro.read())
        except (OSError, ValueError) as erro:
            raise PedidoIncerto(str(erro)) from erro
        if not isinstance(conteudo, dict):
            raise PedidoIncerto("resposta fora do formato")
        return status, conteudo
