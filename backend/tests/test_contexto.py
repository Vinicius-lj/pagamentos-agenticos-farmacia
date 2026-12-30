import pytest

from continuo.contexto import (
    aviso_de_preco_alto,
    chega_a_tempo,
    dias_de_estoque,
    pode_aguardar,
    variacao_percentual,
)


def test_dias_de_estoque_conta_apenas_dias_completos():
    assert dias_de_estoque(25, 2) == 12
    assert dias_de_estoque(-3, 1) == 0
    with pytest.raises(ValueError):
        dias_de_estoque(10, 0)


def test_entrega_precisa_chegar_com_folga():
    assert chega_a_tempo(5, 6)
    assert not chega_a_tempo(5, 5)


def test_espera_recusada_quando_o_estoque_acabaria_antes_da_entrega():
    assert pode_aguardar(6, 12, [5, 1])
    assert not pode_aguardar(7, 12, [5, 1])
    assert not pode_aguardar(1, 12, [])
    assert not pode_aguardar(0, 12, [1])


def test_variacao_em_relacao_a_ultima_compra():
    assert variacao_percentual(4500, 3800) == 18
    assert variacao_percentual(4500, None) is None


@pytest.mark.parametrize(
    ("altas", "estoque", "avisa"),
    [
        ([18, 18], 12, True),
        ([16, 40], 8, True),  # 2 dias de folga
        ([16, 40], 7, False),  # 1 dia de folga
        ([15, 40], 12, False),  # uma opção subiu pouco
        ([None, None], 12, False),  # primeira compra
        ([], 12, False),
    ],
)
def test_aviso_de_preco_alto(altas, estoque, avisa):
    opcoes = [{"variacaoPercentual": a, "prazoEntregaDias": 5} for a in altas]
    assert bool(aviso_de_preco_alto(opcoes, estoque)) == avisa
