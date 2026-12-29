from ambiente import CICLO, LAB_A, MANDATO
from ap2.sdk.jwt_helper import verify_jwt


def test_confirmacao_perdida(amb):
    """Cenário 3, com a mesma falha usada na demonstração."""
    amb.ajustar("farmacia-alfa", LAB_A, perderConfirmacao=True)
    resultado = amb.comprar()
    assert (resultado["situacao"], resultado["encerraCiclo"]) == ("PAGAMENTO_INCERTO", True)
    assert amb.consumo()[:2] == (3800, 1)  # saldo continua reservado
    assert amb.comprar()["situacao"] == "PAGAMENTO_INCERTO"  # insistir não paga

    assert amb.reconciliador.executar() == {"CONFIRMADA": 1}
    compra = amb.compra()
    assert compra["codigo"].startswith("PED-") and compra["recibos"]
    assert len(amb.no.transferencias) == amb.lojas.avisos == 1


def test_resposta_do_envio_perdida_mas_transacao_na_rede(amb):
    amb.no.falha = "resposta_do_envio_perdida"
    assert amb.comprar()["situacao"] == "CONFIRMADA"
    assert len(amb.no.transferencias) == 1


def test_nao_encontrado_espera_vencer_antes_de_liberar(amb):
    amb.no.falha = "envio_perdido"
    assert amb.comprar()["motivo"] == "NAO_CONFIRMADO_NA_REDE"
    assert amb.reconciliador.executar() == {"AGUARDAR": 1}
    amb.relogio.avancar(minutes=5)
    assert amb.reconciliador.executar() == {"LIBERADA": 1}
    assert amb.consumo() == (0, 0, None)
    recibo = verify_jwt(amb.compra()["recibos"]["pagamento"], amb.chave["farmacia"])
    assert recibo["status"] == "Error"

    amb.no.falha = None
    assert amb.comprar()["situacao"] == "CONFIRMADA"
    assert amb.consumo()[:2] == (3800, 1)


def test_lambda_encerrada_depois_do_envio(amb):
    """A execução morre com a transação já na rede. O aviso à farmácia nunca saiu."""
    avisar = amb.servico._avisar_farmacia

    def morrer(*_):
        raise SystemExit

    amb.servico._avisar_farmacia = morrer
    try:
        amb.comprar()
    except SystemExit:
        pass
    amb.servico._avisar_farmacia = avisar
    assert amb.compra()["situacao"] == "PAGAMENTO_PENDENTE"
    assert amb.reconciliador.executar() == {"AGUARDAR": 1}  # pode estar só demorando
    amb.relogio.avancar(minutes=3)
    assert amb.reconciliador.executar() == {"CONFIRMADA": 1}
    assert len(amb.no.transferencias) == 1


def test_farmacia_recusa_pedido_pago(amb):
    amb.lojas.repositorios["farmacia-alfa"].gravar_pedido = lambda *a, **k: True  # a farmácia perde o pedido
    assert amb.comprar()["motivo"] == "FARMACIA_RECUSOU:404"
    assert amb.reconciliador.executar() == {"PENDENCIA": 1}
    assert amb.reconciliador.executar() == {"PENDENCIA": 1}
    (excecao,) = amb.excecoes()
    assert (excecao["tipo"], excecao["transacao"]) == ("PAGO_SEM_PEDIDO", amb.compra()["transacao"])
    assert amb.comprar()["situacao"] == "PENDENCIA"
    assert len(amb.no.transferencias) == 1
    assert amb.consumo()[:2] == (3800, 1)


def test_farmacia_ou_rede_fora_do_ar_nao_libera(amb):
    amb.ajustar("farmacia-alfa", LAB_A, perderConfirmacao=True)
    amb.comprar()
    amb.relogio.avancar(minutes=20)
    amb.lojas.fora_do_ar = True
    assert amb.reconciliador.executar() == {"AGUARDAR": 1}
    amb.lojas.fora_do_ar, amb.no.falha = False, "fora_do_ar"
    assert amb.reconciliador.executar() == {"AGUARDAR": 1}
    amb.no.falha = None
    assert amb.reconciliador.executar() == {"CONFIRMADA": 1}


def test_liberar_restaura_a_ultima_compra_mesmo_com_mandato_revogado(amb):
    amb.comprar()
    antes = amb.consumo()
    amb.relogio.avancar(days=26)
    amb.no.falha = "envio_perdido"
    amb.comprar(ciclo="2027-02")
    amb.revogar()
    amb.relogio.avancar(minutes=5)
    assert amb.reconciliador.conciliar(amb.compra("2027-02")) == "LIBERADA"
    assert amb.consumo() == antes
    assert amb.repo.mandato(MANDATO)["situacao"] == "REVOGADO"


def test_entrega_aumenta_o_estoque_uma_vez(amb):
    amb.comprar()
    assert amb.reconciliador.executar() == {}
    amb.relogio.avancar(days=5)
    assert amb.reconciliador.executar() == {"ENTREGUE": 1}
    assert amb.reconciliador.executar() == {}
    assert amb.repo.estoque(MANDATO)["comprimidos"] == 12 - 5 + 30
    assert amb.servico.consultar_compra("usr_001", MANDATO, CICLO)["entregue"]["entregueEm"]


def test_entrega_repetida_por_execucoes_simultaneas(amb):
    amb.comprar()
    compra = amb.compra()  # as duas execuções leram a compra antes da entrega
    assert amb.reconciliador.entregar(compra) == "ENTREGUE"
    assert amb.reconciliador.entregar(compra) == "AGUARDAR"
    assert amb.repo.estoque(MANDATO)["comprimidos"] == 12 + 30


def test_uma_falha_nao_impede_as_outras(amb):
    amb.gravar("compras", {"mandateId": "quebrada", "ciclo": "x", "situacao": "PAGAMENTO_INCERTO"})
    amb.ajustar("farmacia-alfa", LAB_A, perderConfirmacao=True)
    amb.comprar()
    assert amb.reconciliador.executar() == {"ERRO": 1, "CONFIRMADA": 1}
