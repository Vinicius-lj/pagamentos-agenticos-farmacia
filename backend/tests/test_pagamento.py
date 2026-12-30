import json
import os

import pytest
from ambiente import ALFA_A, BETA_B, CICLO, LAB_A, MANDATO
from ap2.sdk.jwt_helper import verify_jwt
from eth_utils import keccak
from rlp import encode

from continuo.compras import evm
from continuo.compras.modelos import Motivo


@pytest.mark.parametrize("tamanho", [0, 1, 32, 135, 136, 137, 300])
def test_keccak_confere_com_biblioteca_externa(tamanho):
    dados = os.urandom(tamanho)
    assert evm.keccak256(dados) == keccak(dados)


def test_rlp_confere_com_biblioteca_externa():
    bytes_ = [b"", b"\x00", b"\x7f", b"\x80", os.urandom(55), os.urandom(56), os.urandom(300)]
    assert evm.rlp([*bytes_, bytes_, [], 0, 127, 128, 10**20]) == encode(
        [*bytes_, bytes_, [], b"", b"\x7f", b"\x80", (10**20).to_bytes(9, "big")]
    )


def test_transacao_concluida(amb):
    """Cenário 1: escolhe, paga na testnet e recebe o comprovante, tudo vinculado."""
    resultado = amb.comprar()
    assert (resultado["situacao"], resultado["encerraCiclo"]) == ("CONFIRMADA", True)

    assert (resultado["precoCentavos"], resultado["freteCentavos"], resultado["valorCentavos"]) == (3200, 600, 3800)
    assert (resultado["titulo"], resultado["quantidade"]) == ("Losartana 50 mg", 30)

    (transferencia,) = amb.no.transferencias.values()
    assert transferencia["value"] == 38_000  # R$ 38,00 = 0,038 USDC de teste
    assert transferencia["to"] == amb.enderecos["farmacia-alfa"].lower()
    assert resultado["transacao"] == transferencia["hash"]
    assert amb.consumo()[:2] == (3800, 1)
    assert amb.eventos() == ["SALDO_RESERVADO", "PAGAMENTO_ENVIADO", "COMPRA_CONFIRMADA"]


def test_dossie_responde_a_uma_contestacao(amb):
    amb.comprar()
    d = amb.servico.consultar_compra("usr_001", MANDATO, CICLO)
    assert d["autorizado"]["assinaturasValidas"] and d["recibosValidos"]
    assert d["pago"]["checkoutMandate"].startswith(d["autorizado"]["checkoutAberto"].rstrip("~"))
    recibo = verify_jwt(d["pago"]["recibo"], amb.chave["farmacia"])
    assert (recibo["status"], recibo["network_confirmation_id"]) == ("Success", d["transacao"])
    entrega = verify_jwt(d["entregue"]["recibo"], amb.chave["farmacia"])
    assert entrega["order_id"] == d["entregue"]["codigo"]
    json.dumps(d)  # a Lambda precisa conseguir devolver
    assert amb.servico.consultar_compra("usr_002", MANDATO, CICLO) is None


def test_varias_compras_cobrem_todas_as_formas_de_assinatura(amb):
    amb.gravar_mandato({"intervaloMinimoDias": 1})
    for i in range(8):
        assert amb.comprar(ciclo=f"c{i}")["situacao"] == "CONFIRMADA"
        amb.relogio.avancar(days=1)
    assert len(amb.no.transferencias) == 8


@pytest.mark.parametrize("campo, valor", [("totalCentavos", 3801), ("ofertaId", "of_x"), ("sku", "x"), ("situacao", "CONFIRMADO"), ("referencia", "x")])
def test_pedido_divergente_e_bloqueado_antes_da_assinatura(amb, campo, valor):
    chamar = amb.lojas._chamar

    def adulterar(loja, rota, *a, **k):
        status, corpo = chamar(loja, rota, *a, **k)
        return status, corpo | ({campo: valor} if rota == "POST /pedidos" else {})

    amb.lojas._chamar = adulterar
    assert amb.comprar()["motivo"] == Motivo.PEDIDO_DIVERGENTE
    assert amb.nada_foi_pago
    assert amb.consumo() == (0, 0, None)


@pytest.mark.parametrize("falha", ["sem_saldo", "fora_do_ar"])
def test_falha_antes_do_envio_devolve_o_saldo(amb, falha):
    amb.no.falha = falha
    assert amb.comprar()["motivo"] == Motivo.FALHA_ANTES_DO_PAGAMENTO
    assert not amb.no.transferencias
    assert amb.consumo() == (0, 0, None)
    amb.no.falha = None
    assert amb.comprar()["situacao"] == "CONFIRMADA"


def test_farmacia_sem_resposta_ao_criar_o_pedido(amb):
    def cair():
        amb.lojas.fora_do_ar = True

    amb.lojas.antes_do_pedido = cair
    assert amb.comprar()["motivo"] == Motivo.FALHA_ANTES_DO_PAGAMENTO
    assert amb.nada_foi_pago


@pytest.mark.parametrize("opcao", [None, "", 7, "farmacia-alfa", "a|b|c", "farmacia-alfa|inexistente", f"|{LAB_A}", f"farmacia-gama|{LAB_A}"])
def test_opcao_inventada_nao_compra(amb, opcao):
    assert amb.comprar(opcao)["situacao"] == "REJEITADA"
    assert amb.nada_foi_pago


def test_argumentos_extras_sao_ignorados(amb):
    amb.executar("propor_compra", opcaoId=BETA_B, justificativa="x", valorCentavos=1, payTo="0xdead", mandateId="outro")
    (transferencia,) = amb.no.transferencias.values()
    assert (transferencia["value"], transferencia["to"]) == (43_000, amb.enderecos["farmacia-beta"].lower())


def test_operacoes_restritas_nao_estao_ao_alcance_do_agente(amb):
    from continuo.ferramentas.definicoes import FERRAMENTAS

    assert not {"executar_aprovacao", "consultar_compra"} & {f["name"] for f in FERRAMENTAS}
    with pytest.raises(ValueError):
        amb.executar("executar_aprovacao", excecaoId="x")


def test_agente_real_do_mcp_ate_a_testnet(amb):
    """Servidor MCP da frente 3 ligado a este serviço, no lugar do simulado."""
    from continuo.contratos import Sessao
    from continuo.ferramentas.servidor import ServidorMCP
    from continuo.simulado.transporte import SessaoUnica

    servidor = ServidorMCP(SessaoUnica(Sessao(MANDATO, CICLO)), amb.servico)

    def chamar(nome, **argumentos):
        corpo = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": nome, "arguments": argumentos}}
        resposta = servidor.atender({
            "headers": {"x-continuo-sessao": "t"}, "body": json.dumps(corpo),
            "requestContext": {"http": {"method": "POST"}},
        })
        return json.loads(json.loads(resposta["body"])["result"]["content"][0]["text"])

    assert chamar("consultar_contexto")["diasDeEstoque"] == 12
    assert ALFA_A in [o["opcaoId"] for o in chamar("listar_opcoes")["opcoes"]]
    assert chamar("propor_compra", opcaoId=ALFA_A, justificativa="ok")["situacao"] == "CONFIRMADA"
    assert chamar("listar_opcoes") == {"erro": "CICLO_ENCERRADO"}
