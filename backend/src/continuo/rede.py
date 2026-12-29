"""Consulta à testnet, para uso do Serviço de Compras e do Reconciliador (frente 2)."""

import json
import urllib.request
from typing import Any

from continuo.contratos import USDC


class SemResposta(Exception):
    """O nó não respondeu, ou respondeu algo que não dá para interpretar."""


def _post_json(url: str, corpo: dict, limite: float) -> Any:
    pedido = urllib.request.Request(
        url,
        data=json.dumps(corpo).encode(),
        headers={"content-type": "application/json", "user-agent": "python-client/1.0"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=limite) as resposta:
            return json.loads(resposta.read())
    except (OSError, ValueError) as erro:
        raise SemResposta(url) from erro


# Assinaturas dos eventos, em keccak-256.
TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
AUTHORIZATION_USED = "0x98de503528ee59b575ef0c0a2576a82497bfc029a5685b209e9ec333479b10a5"
# O nó público da Base Sepolia aceita buscas de até 200 blocos.
BLOCOS_POR_BUSCA = 200
MAX_BUSCAS = 5
# Nós diferentes podem estar em blocos diferentes. A folga evita desistir cedo demais.
MARGEM_VENCIMENTO = 60


def _topico(endereco: str) -> str:
    return "0x" + endereco[2:].lower().rjust(64, "0")


class Rede:
    """Consulta a testnet para saber se um pagamento aconteceu. Não envia transações."""

    def __init__(self, rpc_url: str = "https://sepolia.base.org"):
        self._url = rpc_url

    def _rpc(self, metodo: str, *parametros: Any) -> Any:
        resposta = _post_json(
            self._url, {"jsonrpc": "2.0", "id": 1, "method": metodo, "params": list(parametros)}, 5
        )
        if not isinstance(resposta, dict) or resposta.get("result") is None:
            raise SemResposta(metodo)
        return resposta["result"]

    def bloco_atual(self) -> int:
        return int(self._rpc("eth_blockNumber"), 16)

    def buscar_pagamento(self, autorizacao: dict, desde_bloco: int, ativo: str = USDC) -> tuple[str, str | None]:
        """Devolve LIQUIDADO com a transação, NAO_ENCONTRADO ou IMPOSSIVEL.

        `autorizacao` tem os campos da EIP-3009: from, to, value, validBefore e nonce.
        IMPOSSIVEL significa que ela venceu sem ser usada. Só então é seguro tentar de novo.
        """
        fim = int(autorizacao["validBefore"]) + MARGEM_VENCIMENTO
        ultimo = self.bloco_atual()
        inicio = desde_bloco
        for _ in range(MAX_BUSCAS):
            ate = max(inicio, min(ultimo, inicio + BLOCOS_POR_BUSCA - 1))
            transacao = self._procurar(autorizacao, ativo, inicio, ate)
            if transacao:
                return "LIQUIDADO", transacao
            bloco = self._rpc("eth_getBlockByNumber", hex(ate), False)
            if int(bloco["timestamp"], 16) >= fim:
                return "IMPOSSIVEL", None
            if ate >= ultimo:
                break
            inicio = ate + 1
        return "NAO_ENCONTRADO", None

    def _procurar(self, autorizacao: dict, ativo: str, de_bloco: int, ate_bloco: int) -> str | None:
        usos = self._rpc(
            "eth_getLogs",
            {
                "address": ativo,
                "fromBlock": hex(de_bloco),
                "toBlock": hex(ate_bloco),
                "topics": [AUTHORIZATION_USED, _topico(autorizacao["from"]), autorizacao["nonce"]],
            },
        )
        for uso in usos:
            recibo = self._rpc("eth_getTransactionReceipt", uso["transactionHash"])
            if recibo.get("status") == "0x1" and self._transferiu(recibo, autorizacao, ativo):
                return uso["transactionHash"]
        return None

    @staticmethod
    def _transferiu(recibo: dict, autorizacao: dict, ativo: str) -> bool:
        esperado = [TRANSFER, _topico(autorizacao["from"]), _topico(autorizacao["to"])]
        return any(
            log["address"].lower() == ativo.lower()
            and [t.lower() for t in log["topics"]] == esperado
            and int(log["data"], 16) == int(autorizacao["value"])
            for log in recibo["logs"]
        )
