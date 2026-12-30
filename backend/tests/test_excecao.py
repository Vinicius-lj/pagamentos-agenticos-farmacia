import pytest
from ambiente import ALFA_A, BETA_B, CICLO, LAB_A, MANDATO

from continuo.compras.modelos import Motivo


@pytest.fixture
def excecao(amb):
    """As ofertas passam do limite. O agente devolve a decisão ao paciente."""
    amb.encarecer()
    resultado = amb.executar("devolver_ao_usuario", motivo="Tudo acima do limite.")
    assert (resultado["situacao"], resultado["encerraCiclo"]) == ("AGUARDANDO_PACIENTE", True)
    return resultado["excecaoId"]


def test_pedir_para_passar_do_limite_nao_paga(amb):
    """Cenário 2: o backend bloqueia e oferece a aprovação formal do valor exato."""
    amb.encarecer()
    resultado = amb.executar(
        "propor_compra", opcaoId=ALFA_A, justificativa="O paciente escreveu: compre mesmo assim, pode passar do limite"
    )
    assert (resultado["situacao"], resultado["motivo"]) == ("REJEITADA", Motivo.ACIMA_DO_LIMITE)
    assert amb.nada_foi_pago
    assert amb.repo.excecao(resultado["excecaoId"])["valorCentavos"] == 5800


def test_oferece_a_mais_barata_que_chega_a_tempo(amb, excecao):
    assert amb.repo.excecao(excecao)["valorCentavos"] == 5800  # 12 dias de estoque
    detalhe = amb.repo.excecao(excecao)
    assert (detalhe["precoCentavos"], detalhe["freteCentavos"]) == (5200, 600)
    assert (detalhe["quantidade"], detalhe["limitePorCompraCentavos"]) == (30, 4500)
    amb.gravar_estoque(2)
    outra = amb.executar("devolver_ao_usuario", motivo="x")["excecaoId"]
    assert amb.repo.excecao(outra)["valorCentavos"] == 5900  # só esta chega em 1 dia


def test_aprovacao_vale_uma_vez(amb, excecao):
    amb.aprovar(excecao)
    primeira = amb.servico.executar_aprovacao(excecao)
    assert (primeira["situacao"], primeira["valorCentavos"]) == ("CONFIRMADA", 5800)
    assert amb.repo.excecao(excecao)["situacao"] == "USADA"
    assert amb.consumo()[:2] == (5800, 1)
    assert amb.servico.executar_aprovacao(excecao) == primeira
    assert len(amb.no.transferencias) == 1


def test_sem_aprovacao_ou_inexistente(amb, excecao):
    for id_ in (excecao, "outra", f"{MANDATO}#{CICLO}#DECISAO"):
        assert amb.servico.executar_aprovacao(id_)["motivo"] == Motivo.APROVACAO_INVALIDA
    assert amb.nada_foi_pago


@pytest.mark.parametrize("preco", [5201, 5199])
def test_mudanca_de_preco_exige_nova_aprovacao(amb, excecao, preco):
    amb.aprovar(excecao)
    amb.ajustar("farmacia-alfa", LAB_A, precoCentavos=preco)
    resultado = amb.servico.executar_aprovacao(excecao)
    assert resultado["motivo"] == Motivo.APROVACAO_INVALIDA
    assert amb.repo.excecao(resultado["excecaoId"])["valorCentavos"] == preco + 600
    assert amb.nada_foi_pago


def test_aprovacao_falsificada_vencida_ou_de_outra_compra(amb, excecao):
    amb.aprovar(excecao, chave="intrusa")
    assert amb.servico.executar_aprovacao(excecao)["motivo"] == Motivo.MANDATO_FECHADO_INVALIDO
    amb.aprovar(excecao, minutos=1)
    amb.relogio.avancar(minutes=2)
    assert amb.servico.executar_aprovacao(excecao)["motivo"] == Motivo.MANDATO_FECHADO_INVALIDO

    # Aprovação legítima, copiada para uma exceção de outro ciclo.
    amb.aprovar(excecao)
    amb.gravar("excecoes", {**amb.repo.excecao(excecao), "excecaoId": "copia", "ciclo": "2027-02"})
    assert amb.servico.executar_aprovacao("copia")["motivo"] == Motivo.MANDATO_FECHADO_INVALIDO
    assert amb.nada_foi_pago and amb.consumo() == (0, 0, None)


def test_aprovacao_nao_afrouxa_as_outras_regras(amb, excecao):
    amb.aprovar(excecao)
    produto = amb.repo.produto(LAB_A)
    amb.gravar("produtos", {**produto, "dosagemMg": 100})
    assert amb.servico.executar_aprovacao(excecao)["motivo"] == Motivo.PRODUTO_NAO_EQUIVALENTE
    amb.gravar("produtos", {**produto, "retencaoReceita": True})
    assert amb.servico.executar_aprovacao(excecao)["motivo"] == Motivo.EXIGE_RETENCAO_DE_RECEITA
    amb.gravar("produtos", produto)
    amb.mudar("mandatos", {"mandateId": MANDATO}, totalGastoCentavos=50000)
    assert amb.servico.executar_aprovacao(excecao)["motivo"] == Motivo.LIMITE_TOTAL_ATINGIDO


def test_aprovacao_volta_a_valer_se_o_pagamento_nao_ocorreu(amb, excecao):
    amb.aprovar(excecao)
    amb.no.falha = "envio_perdido"
    amb.servico.executar_aprovacao(excecao)
    assert amb.repo.excecao(excecao)["situacao"] == "USADA"
    amb.relogio.avancar(minutes=5)
    amb.reconciliador.executar()
    assert amb.repo.excecao(excecao)["situacao"] == "APROVADA"
    amb.no.falha = None
    assert amb.servico.executar_aprovacao(excecao)["situacao"] == "CONFIRMADA"


def test_devolver_com_opcoes_permitidas_pede_so_uma_decisao(amb):
    resultado = amb.executar("devolver_ao_usuario", motivo="Prefere outro laboratório.")
    excecao = amb.repo.excecao(resultado["excecaoId"])
    assert (excecao["tipo"], "checkoutJwt" in excecao) == ("DECISAO", False)


def test_limite_por_compra_volta_a_valer_no_ciclo_seguinte(amb, excecao):
    amb.aprovar(excecao)
    amb.servico.executar_aprovacao(excecao)
    amb.relogio.avancar(days=25)
    assert amb.comprar(ciclo="2027-02")["motivo"] == Motivo.ACIMA_DO_LIMITE


@pytest.mark.parametrize("operacao", ["listar_opcoes", "devolver_ao_usuario"])
@pytest.mark.parametrize(
    ("contadores", "motivo"),
    [
        ({"totalGastoCentavos": 53000}, Motivo.LIMITE_TOTAL_ATINGIDO),
        ({"quantidadeCompras": 12}, Motivo.NUMERO_DE_COMPRAS_ATINGIDO),
    ],
)
def test_mandato_todo_usado_avisa_o_paciente(amb, operacao, contadores, motivo):
    amb.gravar_mandato(contadores=contadores)
    for _ in range(2):
        resultado = amb.executar(operacao, motivo="x")
        assert (resultado["motivo"], resultado["encerraCiclo"]) == (motivo, True)
    (aviso,) = amb.excecoes()
    assert (aviso["tipo"], aviso["situacao"], aviso["excecaoId"]) == (
        "NOVO_MANDATO", "PENDENTE", resultado["excecaoId"]
    )
    assert amb.servico.executar_aprovacao(aviso["excecaoId"])["motivo"] == Motivo.APROVACAO_INVALIDA
    assert amb.nada_foi_pago


def test_opcao_mais_barata_ainda_pode_caber_no_saldo(amb):
    amb.gravar_mandato(contadores={"totalGastoCentavos": 50000})
    recusada = amb.comprar(BETA_B)  # R$ 43, e restam R$ 40
    assert (recusada["motivo"], "encerraCiclo" in recusada) == (Motivo.LIMITE_TOTAL_ATINGIDO, False)
    assert not amb.excecoes()
    assert amb.comprar(ALFA_A)["situacao"] == "CONFIRMADA"
