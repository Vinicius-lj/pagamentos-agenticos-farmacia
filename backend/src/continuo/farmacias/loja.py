"""Regras da farmácia de referência: oferta, pedido e comprovante.

A farmácia não lida com mandatos nem com a testnet. A plataforma, que ela já
autenticou, informa que o pedido foi pago.
"""

import json
import re
import secrets
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

from continuo.farmacias.repositorio import Repositorio
from continuo.http import responder

VALIDADE_DA_OFERTA = 15 * 60
CATALOGO = json.loads((Path(__file__).parent / "catalogo.json").read_text(encoding="utf-8"))

# Situações de um pedido.
AGUARDANDO = "AGUARDANDO_PAGAMENTO"
CONFIRMADO = "CONFIRMADO"

_FORMATOS = {
    "referencia": r"[0-9a-f]{64}",
    "ofertaId": r"of_[0-9a-f]{24}",
    "transacao": r"0x[0-9a-f]{64}",
}


def _iso(segundos: float) -> str:
    return datetime.fromtimestamp(segundos, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _ler_campos(corpo: str, *campos: str) -> list[str] | None:
    try:
        dados = json.loads(corpo)
        valores = [dados[campo] for campo in campos]
        validos = all(re.fullmatch(_FORMATOS[c], v) for c, v in zip(campos, valores, strict=True))
    except (ValueError, KeyError, TypeError):
        return None
    return valores if validos else None


class Loja:
    def __init__(self, loja_id: str, repositorio: Repositorio, relogio: Callable[[], float] = time.time):
        self._produtos = CATALOGO[loja_id]
        self._repo = repositorio
        self._relogio = relogio

    def _produto(self, sku: str) -> dict | None:
        if sku not in self._produtos:
            return None
        return self._produtos[sku] | self._repo.ajuste(sku)

    # GET /ofertas/{sku}
    def ofertar(self, sku: str) -> dict:
        produto = self._produto(sku)
        if produto is None:
            return responder(404, {"erro": "produto_desconhecido"})
        if not produto["disponivel"]:
            return responder(200, {"sku": sku, "disponivel": False})
        validade = int(self._relogio()) + VALIDADE_DA_OFERTA
        oferta = {
            "ofertaId": f"of_{secrets.token_hex(12)}",
            "sku": sku,
            "disponivel": True,
            "precoCentavos": produto["precoCentavos"],
            "freteCentavos": produto["freteCentavos"],
            "prazoEntregaDias": produto["prazoEntregaDias"],
            "validaAte": _iso(validade),
        }
        self._repo.salvar_oferta(oferta | {"validade": validade}, validade + 86400)
        return responder(200, oferta)

    # GET /pedidos/{referencia}
    def consultar(self, referencia: str) -> dict:
        pedido = self._repo.obter_pedido(referencia)
        if pedido is None:
            return responder(404, {"erro": "pedido_desconhecido"})
        return self._responder_pedido(pedido)

    # POST /pedidos
    def pedir(self, corpo: str) -> dict:
        campos = _ler_campos(corpo, "referencia", "ofertaId")
        if campos is None:
            return responder(400, {"erro": "pedido_invalido"})
        referencia, oferta_id = campos

        # Repetir a referência devolve o mesmo pedido. Só um pedido não pago troca de oferta.
        anterior = self._repo.obter_pedido(referencia)
        if anterior and (anterior["ofertaId"] == oferta_id or anterior["situacao"] == CONFIRMADO):
            return self._repetido(anterior, oferta_id)

        oferta = self._repo.obter_oferta(oferta_id)
        if oferta is None or oferta["validade"] <= self._relogio():
            return responder(410, {"erro": "oferta_vencida"})
        produto = self._produto(oferta["sku"])
        if produto is None or not produto["disponivel"]:
            return responder(409, {"erro": "produto_indisponivel"})

        pedido = {
            "referencia": referencia,
            "ofertaId": oferta_id,
            "sku": oferta["sku"],
            "totalCentavos": oferta["precoCentavos"] + oferta["freteCentavos"],
            "prazoEntregaDias": oferta["prazoEntregaDias"],
            "situacao": AGUARDANDO,
        }
        if not self._repo.gravar_pedido(pedido, [AGUARDANDO], aceita_novo=True):
            # O pedido foi pago enquanto esta chamada acontecia.
            return self._repetido(self._repo.obter_pedido(referencia), oferta_id)
        return self._responder_pedido(pedido, 201)

    # POST /pedidos/{referencia}/pagamento
    def confirmar(self, referencia: str, corpo: str) -> dict:
        campos = _ler_campos(corpo, "ofertaId", "transacao")
        if campos is None:
            return responder(400, {"erro": "pagamento_invalido"})
        oferta_id, transacao = campos
        pedido = self._repo.obter_pedido(referencia)
        if pedido is None:
            return responder(404, {"erro": "pedido_desconhecido"})
        if pedido["ofertaId"] != oferta_id:
            return responder(409, {"erro": "pagamento_de_outra_oferta"})

        if pedido["situacao"] == AGUARDANDO:
            agora = datetime.fromtimestamp(self._relogio(), timezone.utc)
            confirmado = pedido | {
                "situacao": CONFIRMADO,
                "transacao": transacao,
                "codigo": f"PED-{secrets.token_hex(4).upper()}",
                "entregaPrevista": (agora + timedelta(days=pedido["prazoEntregaDias"])).strftime("%Y-%m-%d"),
            }
            if self._repo.gravar_pedido(confirmado, [AGUARDANDO]):
                pedido = confirmado
            else:
                # Outra chamada confirmou antes: vale o código que ela gerou.
                pedido = self._repo.obter_pedido(referencia)
        if pedido["transacao"] != transacao:
            return responder(409, {"erro": "pedido_ja_pago"})

        if (self._produto(pedido["sku"]) or {}).get("perderConfirmacao"):
            # Só para o cenário 3 da demonstração: o pedido existe, mas a resposta se perde.
            return responder(504, {"erro": "confirmacao_perdida"})
        return self._responder_pedido(pedido)

    def _repetido(self, pedido: dict, oferta_id: str) -> dict:
        if pedido["ofertaId"] != oferta_id:
            return responder(409, {"erro": "referencia_ja_usada"})
        return self._responder_pedido(pedido)

    @staticmethod
    def _responder_pedido(pedido: dict, status: int = 200) -> dict:
        campos = ["referencia", "ofertaId", "sku", "totalCentavos", "situacao"]
        if pedido["situacao"] == CONFIRMADO:
            campos += ["codigo", "entregaPrevista", "transacao"]
        return responder(status, {campo: pedido[campo] for campo in campos})
