import json
import urllib.error

import boto3
import pytest

from continuo.contratos import referencia_do_ciclo
from continuo.farmacias import cliente
from continuo.farmacias.api import atender
from continuo.farmacias.cliente import PedidoIncerto, Pedidos, validar_oferta
from continuo.farmacias.loja import Loja
from continuo.farmacias.repositorio import Repositorio

SKU = "losartana-50mg-30cp-lab-a"
REFERENCIA = referencia_do_ciclo("mandato-1", "2027-01")
TX = "0x" + "cd" * 32


class Cenario:
    def __init__(self, tabela):
        self.agora = 1_800_000_000
        self.repo = Repositorio(tabela)
        self.loja = Loja("farmacia-alfa", self.repo, lambda: self.agora)

    def chamar(self, rota, corpo=None, **parametros):
        evento = {"routeKey": rota, "pathParameters": parametros, "body": json.dumps(corpo)}
        resposta = atender(evento, self.loja)
        return resposta["statusCode"], json.loads(resposta["body"])

    def oferta(self, sku=SKU):
        return self.chamar("GET /ofertas/{sku}", sku=sku)[1]

    def pedir(self, oferta, referencia=REFERENCIA):
        return self.chamar("POST /pedidos", {"ofertaId": oferta["ofertaId"], "referencia": referencia})

    def pagar(self, oferta, transacao=TX, referencia=REFERENCIA):
        corpo = {"ofertaId": oferta["ofertaId"], "transacao": transacao}
        return self.chamar("POST /pedidos/{referencia}/pagamento", corpo, referencia=referencia)

    def consultar(self, referencia=REFERENCIA):
        return self.chamar("GET /pedidos/{referencia}", referencia=referencia)


@pytest.fixture
def cenario(tabela):
    return Cenario(tabela)


def test_oferta_disponivel_e_valida_para_o_comprador(cenario):
    oferta = cenario.oferta()
    assert oferta["precoCentavos"] == 3200
    assert validar_oferta(SKU, oferta) == oferta


def test_produto_indisponivel_ou_desconhecido(cenario):
    cenario.repo.ajustar(SKU, {"disponivel": False})
    assert cenario.oferta() == {"sku": SKU, "disponivel": False}
    assert cenario.chamar("GET /ofertas/{sku}", sku="outro")[0] == 404


@pytest.mark.parametrize(
    "mudanca",
    [
        {"sku": "outro"},
        {"disponivel": "true"},
        {"precoCentavos": "3200"},
        {"precoCentavos": -1},
        {"precoCentavos": 0},
        {"precoCentavos": True},
        {"validaAte": "amanhã"},
        {"ofertaId": None},
    ],
)
def test_resposta_invalida_conta_como_indisponivel(cenario, mudanca):
    assert validar_oferta(SKU, cenario.oferta() | mudanca) is None


def test_pedido_espera_o_pagamento_com_o_total_da_oferta(cenario):
    assert cenario.consultar()[0] == 404
    status, pedido = cenario.pedir(cenario.oferta())
    assert (status, pedido["situacao"], pedido["totalCentavos"]) == (201, "AGUARDANDO_PAGAMENTO", 3800)
    assert "codigo" not in pedido


def test_pagamento_informado_devolve_comprovante(cenario):
    oferta = cenario.oferta()
    cenario.pedir(oferta)
    status, pedido = cenario.pagar(oferta)
    assert (status, pedido["situacao"], pedido["transacao"]) == (200, "CONFIRMADO", TX)
    assert pedido["codigo"].startswith("PED-")
    assert cenario.consultar() == (200, pedido)


def test_repetir_as_chamadas_devolve_o_mesmo_pedido(cenario):
    oferta = cenario.oferta()
    assert cenario.pedir(oferta)[1] == cenario.pedir(oferta)[1]
    pago = cenario.pagar(oferta)
    assert cenario.pagar(oferta) == pago
    assert cenario.pedir(oferta) == pago


def test_pedido_pago_nao_muda(cenario):
    oferta = cenario.oferta()
    cenario.pedir(oferta)
    _, pago = cenario.pagar(oferta)
    assert cenario.pedir(cenario.oferta())[1]["erro"] == "referencia_ja_usada"
    assert cenario.pagar(oferta, "0x" + "ef" * 32)[1]["erro"] == "pedido_ja_pago"
    assert cenario.consultar()[1] == pago


def test_pagamento_de_outra_oferta_e_recusado(cenario):
    antiga, nova = cenario.oferta(), cenario.oferta()
    cenario.pedir(antiga)
    assert cenario.pedir(nova)[0] == 201  # um pedido não pago pode trocar de oferta
    assert cenario.pagar(antiga) == (409, {"erro": "pagamento_de_outra_oferta"})
    assert cenario.consultar()[1]["situacao"] == "AGUARDANDO_PAGAMENTO"


def test_pagamento_de_pedido_que_nao_existe(cenario):
    assert cenario.pagar(cenario.oferta())[0] == 404


def test_pagamento_que_chega_depois_da_validade_da_oferta_e_aceito(cenario):
    oferta = cenario.oferta()
    cenario.pedir(oferta)
    cenario.agora += 3600
    assert cenario.pagar(oferta)[0] == 200


def test_demonstracao_de_confirmacao_perdida(cenario):
    cenario.repo.ajustar(SKU, {"perderConfirmacao": True})
    oferta = cenario.oferta()
    cenario.pedir(oferta)
    assert cenario.pagar(oferta)[0] == 504
    assert cenario.consultar()[1]["situacao"] == "CONFIRMADO"


def test_oferta_vencida_ou_produto_que_acabou(cenario):
    oferta = cenario.oferta()
    cenario.repo.ajustar(SKU, {"disponivel": False})
    assert cenario.pedir(oferta)[0] == 409
    cenario.agora += 3600
    assert cenario.pedir(oferta)[0] == 410


def test_chamadas_malformadas(cenario):
    for corpo in (None, [], {}, {"ofertaId": 1, "referencia": 2}, {"ofertaId": "of_x", "referencia": "../x"}):
        assert cenario.chamar("POST /pedidos", corpo)[0] == 400
    oferta = cenario.oferta()
    cenario.pedir(oferta)
    for transacao in ("", "0x1", None, TX + "0"):
        assert cenario.pagar(oferta, transacao)[0] == 400


class TestCliente:
    @pytest.fixture
    def pedidos(self):
        return Pedidos("https://farmacia.test/", boto3.Session("chave", "segredo", region_name="us-east-1"))

    def test_chamada_assinada(self, pedidos, monkeypatch):
        enviados = []

        class Resposta:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *_):
                pass

            def read(self):
                return b'{"situacao": "CONFIRMADO"}'

        def abrir(pedido, timeout):
            enviados.append(pedido)
            return Resposta()

        monkeypatch.setattr(cliente.urllib.request, "urlopen", abrir)
        assert pedidos.informar_pagamento(REFERENCIA, "of_1", TX) == (200, {"situacao": "CONFIRMADO"})
        assert enviados[0].full_url == f"https://farmacia.test/pedidos/{REFERENCIA}/pagamento"
        assert enviados[0].get_header("Authorization").startswith("AWS4-HMAC-SHA256")
        assert json.loads(enviados[0].data) == {"ofertaId": "of_1", "transacao": TX}

    @pytest.mark.parametrize(
        "erro", [TimeoutError(), urllib.error.HTTPError("https://farmacia.test", 504, "", {}, None)]
    )
    def test_falta_de_resposta_e_incerteza(self, pedidos, monkeypatch, erro):
        def falhar(*_, **__):
            raise erro

        monkeypatch.setattr(cliente.urllib.request, "urlopen", falhar)
        with pytest.raises(PedidoIncerto):
            pedidos.consultar(REFERENCIA)
