import pytest
from ambiente import ALFA_A, BETA_B, CICLO, LAB_B

from continuo.compras.modelos import Motivo
from continuo.compras.repositorio import EstadoMudou
from continuo.contratos import nonce_do_pagamento, referencia_do_ciclo


def interromper(amb, acao):
    """Roda `acao` uma vez, depois das verificações e logo antes da reserva."""
    reservar = amb.repo.reservar

    def com_interrupcao(*args):
        amb.repo.reservar = reservar
        acao()
        return reservar(*args)

    amb.repo.reservar = com_interrupcao


def test_mesmo_gatilho_duas_vezes_gera_um_pagamento(amb):
    primeira, segunda = amb.comprar(), amb.comprar(BETA_B)
    assert primeira == segunda
    assert len(amb.no.transferencias) == 1
    assert amb.consumo()[:2] == (3800, 1)


@pytest.mark.parametrize("operacao", ["consultar_contexto", "listar_opcoes", "aguardar", "devolver_ao_usuario"])
def test_com_compra_no_ciclo_qualquer_acao_devolve_o_estado(amb, operacao):
    amb.comprar()
    resultado = amb.executar(operacao, dias=1, motivo="x")
    assert (resultado["situacao"], resultado["encerraCiclo"]) == ("CONFIRMADA", True)


def test_execucoes_simultaneas_do_mesmo_ciclo(amb):
    interromper(amb, lambda: amb.comprar(BETA_B))
    assert amb.comprar(ALFA_A)["sku"] == LAB_B
    assert len(amb.no.transferencias) == 1
    assert amb.consumo()[:2] == (4300, 1)


@pytest.mark.parametrize("anteriores", [0, 1])
def test_ciclos_simultaneos_nao_gastam_o_mesmo_saldo(amb, anteriores):
    amb.gravar_mandato(maxTotalCentavos=3800 * (anteriores + 1) + 100)
    if anteriores:
        amb.comprar(ciclo="2026-12")
        amb.relogio.avancar(days=25)
    interromper(amb, lambda: amb.comprar(ciclo="2027-02"))
    assert amb.comprar()["motivo"] == Motivo.LIMITE_TOTAL_ATINGIDO
    assert len(amb.no.transferencias) == anteriores + 1


def test_intervalo_minimo_entre_ciclos(amb):
    amb.comprar()
    assert amb.comprar(ciclo="2027-02")["motivo"] == Motivo.INTERVALO_MINIMO
    amb.relogio.avancar(days=25)
    assert amb.comprar(ciclo="2027-02")["situacao"] == "CONFIRMADA"


def test_execucao_atrasada_nao_usa_a_reserva_de_outra(amb):
    """Duas execuções morrem logo após reservar. A primeira 'acorda' e tenta enviar o pagamento."""
    marcar_envio, envios = amb.repo.marcar_envio, []

    def morrer(*args, **campos):
        envios.append((args, campos))
        raise SystemExit  # a Lambda foi encerrada: nenhum tratamento de erro roda

    amb.repo.marcar_envio = morrer
    with pytest.raises(SystemExit):
        amb.comprar()
    assert amb.reconciliador.executar() == {"AGUARDAR": 1}
    amb.relogio.avancar(minutes=5)
    assert amb.reconciliador.executar() == {"LIBERADA": 1}
    with pytest.raises(SystemExit):
        amb.comprar()

    (args, campos), _ = envios
    with pytest.raises(EstadoMudou):
        marcar_envio(*args, **campos)
    assert amb.compra()["situacao"] == "RESERVADA"
    assert amb.consumo()[:2] == (3800, 1)
    assert not amb.no.transferencias


def test_uma_transacao_por_vez(amb):
    """Carteira ocupada por outra compra: não envia, devolve o saldo e permite repetir."""
    assert amb.repo.travar_carteira("outra", amb.relogio.agora)
    assert amb.comprar()["motivo"] == Motivo.CONFLITO
    assert amb.nada_foi_pago and amb.consumo() == (0, 0, None)
    amb.repo.soltar_carteira("intrusa")
    assert not amb.repo.travar_carteira("mais-uma", amb.relogio.agora)
    amb.relogio.avancar(seconds=61)  # a dona da trava caiu
    assert amb.comprar()["situacao"] == "CONFIRMADA"
    assert amb.repo.travar_carteira("depois", amb.relogio.agora)  # foi solta ao terminar


def test_nonce_depende_so_do_mandato_e_do_ciclo(amb):
    amb.comprar()
    esperado = nonce_do_pagamento(referencia_do_ciclo("7f0c6c1e-5b0e-4d53-9a43-0d6f3f1f9a11", CICLO))
    assert list(amb.no.transferencias) == [esperado[2:]]
