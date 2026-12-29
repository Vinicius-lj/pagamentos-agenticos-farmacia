from datetime import timedelta

import pytest
from ambiente import ALFA_A, BETA_B, LAB_A, MANDATO

from continuo.compras.ap2 import verificar_abertos
from continuo.compras.modelos import Bloqueio, Motivo, para_texto
from continuo.compras.regras import Consumo, ler_mandato, ler_oferta, verificar_consumo, verificar_valor


@pytest.fixture
def mandato(amb):
    return ler_mandato(*verificar_abertos(amb.repo.mandato(MANDATO), amb.chave["plataforma"]))


def motivo(funcao, *args):
    with pytest.raises(Bloqueio) as erro:
        funcao(*args)
    return erro.value.motivo


def test_limites_saem_do_mandato_ap2(mandato):
    assert (mandato.max_por_compra, mandato.max_total, mandato.max_compras) == (4500, 54000, 12)


def test_limite_por_compra(mandato):
    verificar_valor(mandato, 4500)
    assert motivo(verificar_valor, mandato, 4501) == Motivo.ACIMA_DO_LIMITE


def test_limite_por_compra_inclui_o_frete(amb):
    amb.ajustar("farmacia-alfa", LAB_A, precoCentavos=3901)  # frete de 600
    assert amb.comprar()["motivo"] == Motivo.ACIMA_DO_LIMITE
    assert amb.nada_foi_pago


def test_limite_total(amb, mandato):
    agora = amb.relogio()
    verificar_consumo(mandato, Consumo(total=50000), 4000, agora)
    assert motivo(verificar_consumo, mandato, Consumo(total=50001), 4000, agora) == Motivo.LIMITE_TOTAL_ATINGIDO


def test_numero_de_compras(amb, mandato):
    agora = amb.relogio()
    verificar_consumo(mandato, Consumo(compras=11), 4000, agora)
    assert motivo(verificar_consumo, mandato, Consumo(compras=12), 4000, agora) == Motivo.NUMERO_DE_COMPRAS_ATINGIDO


def test_intervalo_minimo(amb, mandato):
    agora = amb.relogio()
    verificar_consumo(mandato, Consumo(ultima_compra=agora - timedelta(days=25)), 4000, agora)
    cedo = Consumo(ultima_compra=agora - timedelta(days=25) + timedelta(seconds=1))
    assert motivo(verificar_consumo, mandato, cedo, 4000, agora) == Motivo.INTERVALO_MINIMO


@pytest.mark.parametrize(
    "defeito",
    [
        {"disponivel": False}, {"disponivel": "sim"}, {"sku": "outro"}, {"precoCentavos": 0},
        {"precoCentavos": 32.5}, {"precoCentavos": True}, {"freteCentavos": -800},
        {"validaAte": "2020-01-10T12:00:00Z"}, {"validaAte": "amanhã"}, {"ofertaId": None},
    ],
)
def test_oferta_malformada_ou_vencida_conta_como_indisponivel(amb, defeito):
    agora = amb.relogio()
    dados = {
        "ofertaId": "of_1", "sku": LAB_A, "disponivel": True, "precoCentavos": 3200,
        "freteCentavos": 800, "prazoEntregaDias": 2, "validaAte": para_texto(agora + timedelta(minutes=15)),
    }
    ler_oferta(dados, LAB_A, agora)
    assert motivo(ler_oferta, {**dados, **defeito}, LAB_A, agora) == Motivo.OFERTA_INDISPONIVEL


@pytest.mark.parametrize("dados", [None, [], "texto", {}])
def test_resposta_que_nao_e_oferta(amb, dados):
    assert motivo(ler_oferta, dados, LAB_A, amb.relogio()) == Motivo.OFERTA_INDISPONIVEL


def test_lista_so_o_que_o_mandato_permite(amb):
    """Fora da lista: outra dosagem, farmácia sem o produto e oferta acima do limite."""
    amb.gravar("produtos", {**amb.repo.produto(LAB_A), "sku": "losartana-100mg-30cp-lab-a", "dosagemMg": 100})
    amb.ajustar("farmacia-alfa", "losartana-50mg-30cp-lab-b", precoCentavos=9000)
    opcoes = amb.executar("listar_opcoes")["opcoes"]
    assert [o["opcaoId"] for o in opcoes] == [ALFA_A, BETA_B]
    assert [o["chegaATempo"] for o in opcoes] == [True, True]


def test_lista_vazia_informa_o_motivo(amb):
    amb.encarecer()
    assert amb.executar("listar_opcoes") == {"opcoes": [], "motivo": Motivo.ACIMA_DO_LIMITE}
    amb.lojas.fora_do_ar = True
    assert amb.executar("listar_opcoes") == {"opcoes": [], "motivo": Motivo.OFERTA_INDISPONIVEL}
