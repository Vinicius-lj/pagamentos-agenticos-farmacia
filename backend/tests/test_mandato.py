from datetime import timedelta

import pytest
from ambiente import MANDATO

from continuo.compras.modelos import Motivo
from continuo.compras.repositorio import EstadoMudou


@pytest.mark.parametrize("campo", ["checkoutAberto", "pagamentoAberto", "regras"])
def test_documento_adulterado_no_banco(amb, campo):
    """Troca um caractere do conteúdo assinado de cada documento."""
    original = amb.repo.mandato(MANDATO)[campo]
    cabecalho, conteudo, resto = original.split(".", 2)
    trocado = ("A" if conteudo[10] != "A" else "B")
    amb.mudar("mandatos", {"mandateId": MANDATO}, **{campo: f"{cabecalho}.{conteudo[:10]}{trocado}{conteudo[11:]}.{resto}"})
    resultado = amb.comprar()
    assert (resultado["motivo"], resultado["encerraCiclo"]) == (Motivo.MANDATO_INVALIDO, True)
    assert amb.nada_foi_pago


@pytest.mark.parametrize("campo", ["checkoutAberto", "pagamentoAberto", "regras"])
def test_documento_ausente(amb, campo):
    amb.mudar("mandatos", {"mandateId": MANDATO}, **{campo: ""})
    assert amb.comprar()["motivo"] == Motivo.MANDATO_INVALIDO


def test_assinado_por_outra_chave(amb):
    amb.gravar_mandato(chave="intrusa")
    assert amb.comprar()["motivo"] == Motivo.MANDATO_INVALIDO


@pytest.mark.parametrize("campo", ["checkoutAberto", "pagamentoAberto", "regras"])
def test_documentos_de_mandatos_diferentes_nao_se_misturam(amb, campo):
    """Todos assinados pela plataforma, mas de outra autorização mais permissiva."""
    outro = amb.emitir(maxPorCompraCentavos=99999)
    amb.mudar("mandatos", {"mandateId": MANDATO}, **{campo: outro[campo]})
    assert amb.comprar()["motivo"] == Motivo.MANDATO_INVALIDO


def test_mandato_inteiro_de_outro_paciente(amb):
    amb.gravar("mandatos", {"mandateId": MANDATO, "situacao": "ATIVO", **amb.emitir({"mandateId": "outro"})})
    assert amb.comprar()["motivo"] == Motivo.MANDATO_INVALIDO


def test_inexistente_revogado_e_vencido(amb):
    amb.revogar()
    assert amb.comprar()["motivo"] == Motivo.MANDATO_INATIVO
    amb.gravar_mandato(fim=amb.relogio.agora + timedelta(minutes=1))
    amb.relogio.avancar(minutes=1)
    assert amb.comprar()["motivo"] == Motivo.MANDATO_FORA_DA_VALIDADE
    amb.gravar_mandato(inicio=amb.relogio.agora + timedelta(minutes=1))
    assert amb.comprar()["motivo"] == Motivo.MANDATO_FORA_DA_VALIDADE
    amb.db.Table("mandatos").delete_item(Key={"mandateId": MANDATO})
    assert amb.comprar()["motivo"] == Motivo.MANDATO_INEXISTENTE
    assert amb.nada_foi_pago


@pytest.mark.parametrize(
    "regras, limites",
    [
        ({"intervaloMinimoDias": 0}, {}),
        ({"aceitaGenerico": "sim"}, {}),
        ({"dosagemMg": None}, {}),
        ({}, {"maxPorCompraCentavos": 0}),
        ({}, {"maxCompras": None}),
        ({}, {"farmacias": []}),
    ],
)
def test_restricao_malformada_nunca_vira_permissao(amb, regras, limites):
    amb.gravar_mandato(regras, **limites)
    assert amb.comprar()["motivo"] == Motivo.MANDATO_INVALIDO


def test_revogacao_no_meio_da_compra(amb):
    """Depois da reserva e antes do envio: nada é pago, e o saldo volta."""
    amb.lojas.antes_do_pedido = amb.revogar
    assert amb.comprar()["situacao"] == "REJEITADA"
    assert not amb.no.transferencias
    assert amb.consumo() == (0, 0, None)


def test_revogacao_antes_da_reserva(amb):
    reservar = amb.repo.reservar

    def revogar_e_reservar(*args):
        amb.revogar()
        with pytest.raises(EstadoMudou):
            reservar(*args)
        raise EstadoMudou

    amb.repo.reservar = revogar_e_reservar
    assert amb.comprar()["motivo"] == Motivo.MANDATO_INATIVO
    assert amb.nada_foi_pago
