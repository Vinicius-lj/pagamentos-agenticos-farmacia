import pytest

from continuo import rede
from continuo.contratos import USDC, nonce_do_pagamento, referencia_do_ciclo, valor_do_pagamento

AGORA = 1_800_000_000
FARMACIA = "0x" + "a1" * 20
CARTEIRA = "0x" + "b2" * 20
REFERENCIA = referencia_do_ciclo("mandato-1", "2027-01")
TX = "0x" + "cd" * 32


def test_conversao_de_demonstracao():
    assert valor_do_pagamento(20000) == 200_000  # R$ 200,00 = 0,20 USDC


class TestRede:
    AUTORIZACAO = {
        "from": CARTEIRA,
        "to": FARMACIA,
        "value": "38000",
        "validBefore": str(AGORA + 100),
        "nonce": nonce_do_pagamento(REFERENCIA),
    }

    def buscar(self, monkeypatch, uso_no_bloco=None, atual=120, horario=AGORA, valor=38000, status="0x1"):
        """Simula um nó com um bloco a cada 2 segundos e o limite de 200 blocos por busca."""

        def responder(url, corpo, _):
            metodo, parametros = corpo["method"], corpo["params"]
            if metodo == "eth_blockNumber":
                return {"result": hex(atual)}
            if metodo == "eth_getBlockByNumber":
                numero = int(parametros[0], 16)
                return {"result": {"number": parametros[0], "timestamp": hex(horario - (atual - numero) * 2)}}
            if metodo == "eth_getLogs":
                de, ate = (int(parametros[0][c], 16) for c in ("fromBlock", "toBlock"))
                if ate - de >= 200:
                    return {"error": {"code": -32614}}
                achou = uso_no_bloco is not None and de <= uso_no_bloco <= ate
                return {"result": [{"transactionHash": TX}] if achou else []}
            transferencia = {
                "address": USDC,
                "topics": [rede.TRANSFER, rede._topico(CARTEIRA), rede._topico(FARMACIA)],
                "data": hex(valor),
            }
            return {"result": {"status": status, "logs": [transferencia]}}

        monkeypatch.setattr(rede, "_post_json", responder)
        return rede.Rede("http://rpc").buscar_pagamento(self.AUTORIZACAO, 100)

    def test_encontra_a_transacao(self, monkeypatch):
        assert self.buscar(monkeypatch, 110) == ("LIQUIDADO", TX)

    def test_busca_por_trechos_quando_ha_muitos_blocos(self, monkeypatch):
        assert self.buscar(monkeypatch, 350, atual=400) == ("LIQUIDADO", TX)

    def test_ignora_transacao_com_outro_valor_ou_que_falhou(self, monkeypatch):
        assert self.buscar(monkeypatch, 110, valor=1)[0] == "NAO_ENCONTRADO"
        assert self.buscar(monkeypatch, 110, status="0x0")[0] == "NAO_ENCONTRADO"

    def test_so_desiste_com_folga_depois_do_vencimento(self, monkeypatch):
        vencimento = AGORA + 100
        assert self.buscar(monkeypatch)[0] == "NAO_ENCONTRADO"
        assert self.buscar(monkeypatch, horario=vencimento + 59)[0] == "NAO_ENCONTRADO"
        assert self.buscar(monkeypatch, horario=vencimento + 60)[0] == "IMPOSSIVEL"

    def test_erro_do_rpc_nao_vira_resposta(self, monkeypatch):
        monkeypatch.setattr(rede, "_post_json", lambda *_: {"error": {"code": -32000}})
        with pytest.raises(rede.SemResposta):
            rede.Rede("http://rpc").bloco_atual()
