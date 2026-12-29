"""Verificação com o SDK do AP2, a última barreira antes de a carteira assinar."""

from dataclasses import replace
from datetime import timedelta

import pytest
from ambiente import LAB_A, LAB_B, MANDATO

from continuo.compras import ap2
from continuo.compras.modelos import Bloqueio, Motivo

ITEM = ap2.Item("ref-1", "farmacia-alfa", "Farmácia Alfa", LAB_A, "Losartana 50 mg", 3200, 600)


@pytest.fixture
def conferir(amb):
    """Fecha os mandatos para `item` e verifica. Devolve o detalhe da recusa, ou None."""

    def executar(item=ITEM, esperado=ITEM, chave="agente", assina_checkout="farmacia", espera=0, outro=None, **uso):
        registro, agora = amb.repo.mandato(MANDATO), amb.relogio()
        checkout = ap2.assinar_checkout(item, amb.chave[assina_checkout])
        fechados = ap2.fechar_mandatos(registro, checkout, amb.chave[chave], agora, agora + timedelta(minutes=5))
        amb.relogio.avancar(minutes=espera)
        try:
            ap2.verificar_fechados(
                fechados, outro or checkout, esperado, amb.chave["plataforma"], amb.chave["farmacia"],
                amb.relogio(), abertos=registro, **uso,
            )
        except Bloqueio as b:
            assert b.motivo == Motivo.MANDATO_FECHADO_INVALIDO
            return b.detalhe

    return executar


def test_dentro_das_restricoes(conferir):
    assert conferir() is None


def test_fechado_com_outra_chave(conferir):
    """Só a chave citada no mandato aberto pode fechá-lo."""
    assert conferir(chave="intrusa")


def test_checkout_nao_assinado_pela_farmacia(conferir):
    assert conferir(assina_checkout="intrusa")


def test_checkout_diferente_do_autorizado(amb, conferir):
    outro = ap2.assinar_checkout(replace(ITEM, preco=100), amb.chave["farmacia"])
    assert conferir(outro=outro)


@pytest.mark.parametrize(
    "mudanca, trecho",
    [
        ({"preco": 4000}, "exceeds maximum 4500"),
        ({"farmacia_id": "farmacia-gama"}, "not in allowed list"),
        ({"sku": "losartana-100mg-30cp-lab-a"}, ""),
    ],
)
def test_fora_das_restricoes_do_mandato_aberto(conferir, mudanca, trecho):
    item = replace(ITEM, **mudanca)
    assert trecho in (conferir(item, item) or "aceitou")
    assert conferir(item, item) is not None


@pytest.mark.parametrize("mudanca", [{"preco": 3100}, {"sku": LAB_B}, {"farmacia_id": "farmacia-beta"}, {"referencia": "ref-2"}])
def test_permitido_pelo_mandato_mas_de_outra_compra(conferir, mudanca):
    assert conferir(replace(ITEM, **mudanca), ITEM)


def test_orcamento_e_numero_de_usos(conferir):
    assert conferir(gasto=50200, usos=11) is None
    assert "budget" in conferir(gasto=50201)
    assert "Maximum occurrences" in conferir(usos=12)


def test_vencido(conferir):
    assert conferir(espera=11)  # o SDK tolera 5 minutos de diferença de relógio


def test_sdk_nao_grava_mandatos_em_arquivo(amb, conferir):
    import os

    import ap2.sdk.mandate as sdk

    assert conferir() is None
    assert sdk.LOG_FILE_PATH == os.devnull
