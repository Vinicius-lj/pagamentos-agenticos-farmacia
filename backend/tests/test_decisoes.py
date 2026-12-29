"""Contexto, espera e nova consulta. Os cálculos estão em test_contexto.py."""

import pytest
from ambiente import CICLO, MANDATO

from continuo.compras.modelos import Motivo


def test_contexto_desconta_o_consumo_e_traz_a_ultima_compra(amb):
    amb.relogio.avancar(days=3)
    contexto = amb.executar("consultar_contexto")
    assert (contexto["diasDeEstoque"], contexto["ultimaCompra"]) == (9, None)
    assert contexto["preferencia"].startswith("Prefiro o mesmo laboratório")
    amb.comprar()
    amb.relogio.avancar(days=25)
    ultima = amb.executar("consultar_contexto", "2027-02")["ultimaCompra"]
    assert ultima == {"laboratorio": "Laboratório A", "totalCentavos": 3800}
    assert amb.executar("listar_opcoes", "2027-02")["opcoes"][0]["variacaoPercentual"] == 0


def test_sem_estoque_cadastrado_nao_adivinha(amb):
    amb.db.Table("estoques").delete_item(Key={"mandateId": MANDATO})
    resultado = amb.executar("consultar_contexto")
    assert (resultado["motivo"], resultado["encerraCiclo"]) == (Motivo.ESTOQUE_DESCONHECIDO, True)


@pytest.mark.parametrize("dias", [7, 0, -1, None, "2", True])
def test_espera_recusada(amb, dias):
    """12 dias de estoque e entrega em até 5, com 1 de folga: no máximo 6 dias."""
    assert amb.executar("aguardar", dias=dias, motivo="x")["motivo"] == Motivo.ESTOQUE_PODE_ACABAR


def test_espera_agenda_uma_nova_consulta_do_mesmo_ciclo(amb):
    resultado = amb.executar("aguardar", dias=6, motivo="Preço alto.")
    assert (resultado["situacao"], resultado["encerraCiclo"]) == ("AGENDADA", True)
    amb.relogio.avancar(days=5)
    assert amb.reconciliador.executar() == {}
    amb.relogio.avancar(days=1)
    assert amb.reconciliador.executar() == {"CICLO_RETOMADO": 1}
    assert amb.reconciliador.executar() == {}
    assert amb.retomados == [(MANDATO, CICLO)]


def test_revogado_nao_retoma_o_ciclo(amb):
    amb.executar("aguardar", dias=1, motivo="x")
    amb.revogar()
    amb.relogio.avancar(days=2)
    assert amb.reconciliador.executar() == {}
