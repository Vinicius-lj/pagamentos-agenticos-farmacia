"""Os scripts da demonstração, rodando sobre o Serviço de Compras completo."""

import json
import sys
from pathlib import Path

import pytest
from ambiente import MANDATO

sys.path.insert(0, str(Path(__file__).parents[2] / "scripts"))

import popular_dados  # noqa: E402
import saidas  # noqa: E402
import testar_compra  # noqa: E402

from continuo.compras.regras import ler_mandato, verificar_produto  # noqa: E402
from continuo.compras.ap2 import verificar_abertos  # noqa: E402
from continuo.compras.modelos import Bloqueio  # noqa: E402
from continuo.compras.repositorio import _simples  # noqa: E402


@pytest.fixture
def demo(amb):
    """Banco vazio, preenchido apenas pelos scripts."""
    tabelas = {n: amb.db.Table(n) for n in ("mandatos", "produtos", "farmacias", "estoques")}
    for nome, chave in (("produtos", "sku"), ("farmacias", "farmaciaId"), ("mandatos", "mandateId")):
        for item in tabelas[nome].scan()["Items"]:
            tabelas[nome].delete_item(Key={chave: item[chave]})
    urls = dict.fromkeys(popular_dados.FARMACIAS, "https://loja.teste/")
    popular_dados.cadastrar(tabelas, urls, {})

    class Compras:
        def executar(self, operacao, sessao, argumentos):
            if operacao == "consultar_compra":
                return json.loads(json.dumps(amb.servico.consultar_compra(**{
                    "user_id": argumentos["userId"], "mandate_id": argumentos["mandateId"], "ciclo": argumentos["ciclo"],
                })))
            return amb.servico.executar(operacao, sessao, argumentos)

    def rodar(cenario, limite=testar_compra.LIMITE):
        mandato = testar_compra.criar_autorizacao(
            tabelas, amb.chave["plataforma"], amb.chave["agente"], amb.relogio.agora, limite
        )
        resultado = testar_compra.executar(
            cenario, mandato, Compras(), amb.lojas.repositorios["farmacia-alfa"],
            dormir=lambda s: (amb.relogio.avancar(seconds=s), amb.reconciliador.executar()),
            avisar=lambda t: None,
        )
        testar_compra.cancelar(tabelas, mandato)
        assert amb.repo.mandato(mandato)["situacao"] == "REVOGADO"
        return resultado

    amb.rodar, amb.tabelas = rodar, tabelas
    return amb


@pytest.mark.parametrize("cenario", ["concluida", "confirmacao-perdida"])
def test_cenarios_com_pagamento(demo, cenario):
    resultado = demo.rodar(cenario)
    assert testar_compra.passou(cenario, resultado)
    assert len(demo.no.transferencias) == 1
    assert demo.lojas.repositorios["farmacia-alfa"].ajuste(testar_compra.SKU) == {}


def test_cenario_bloqueado(demo):
    assert testar_compra.passou("bloqueada", demo.rodar("bloqueada", limite=1000))
    assert demo.nada_foi_pago


def test_resultado_inesperado_nao_e_dado_como_comprovado(demo):
    assert not testar_compra.passou("bloqueada", demo.rodar("concluida"))
    assert not testar_compra.passou("confirmacao-perdida", demo.rodar("concluida"))


def test_ajuste_da_farmacia_e_devolvido_mesmo_com_falha(demo):
    loja = demo.lojas.repositorios["farmacia-alfa"]
    loja.ajustar(testar_compra.SKU, {"precoCentavos": 3300})

    class Quebrado:
        def executar(self, *_):
            assert loja.ajuste(testar_compra.SKU)["perderConfirmacao"]
            raise RuntimeError

    with pytest.raises(RuntimeError):
        testar_compra.executar("confirmacao-perdida", MANDATO, Quebrado(), loja)
    assert loja.ajuste(testar_compra.SKU) == {"precoCentavos": 3300}


def test_so_os_produtos_equivalentes_passam_nas_regras(demo):
    mandato = testar_compra.criar_autorizacao(
        demo.tabelas, demo.chave["plataforma"], demo.chave["agente"], demo.relogio.agora, 4500
    )
    lido = ler_mandato(*verificar_abertos(demo.repo.mandato(mandato), demo.chave["plataforma"]))
    aceitos = []
    for produto in popular_dados.PRODUTOS:
        try:
            verificar_produto(lido, _simples(demo.tabelas["produtos"].get_item(Key={"sku": produto["sku"]})["Item"]))
            aceitos.append(produto["sku"])
        except Bloqueio:
            pass
    assert aceitos == ["losartana-50mg-30cp-lab-a", "losartana-50mg-30cp-lab-b"]


def test_cadastro_cobre_o_catalogo_das_farmacias():
    catalogo = json.loads(
        (Path(popular_dados.__file__).parents[1] / "backend/src/continuo/farmacias/catalogo.json").read_text(encoding="utf-8")
    )
    assert set(catalogo) == set(popular_dados.FARMACIAS)
    assert {sku for loja in catalogo.values() for sku in loja} <= {p["sku"] for p in popular_dados.PRODUTOS}


def test_recebimento_informado_e_validado(demo):
    urls = dict.fromkeys(popular_dados.FARMACIAS, "https://loja.teste")
    meu = "0x" + "aB" * 20
    popular_dados.cadastrar(demo.tabelas, urls, {"farmacia-alfa": meu})
    assert demo.repo.farmacia("farmacia-alfa")["enderecoRecebimento"] == meu
    assert demo.repo.farmacia("farmacia-beta")["enderecoRecebimento"] == popular_dados.endereco_sem_dono("farmacia-beta")
    with pytest.raises(SystemExit):
        popular_dados.cadastrar(demo.tabelas, urls, {"farmacia-alfa": "0x123"})


def test_saida_do_deploy():
    valores = {"ApiUrl": "a", "ComprasFuncao12345678": "b", "ComprasFuncaoReconciliador12345678": "c"}
    assert (saidas.saida(valores, "ApiUrl"), saidas.saida(valores, "ComprasFuncao")) == ("a", "b")
    with pytest.raises(SystemExit):
        saidas.saida(valores, "Outra")


def test_saldos(amb):
    class Rede:
        def _rpc(self, metodo, *p):
            if metodo == "eth_call":
                assert p[0]["data"] == "0x70a08231" + "0" * 24 + amb.carteira.endereco[2:].lower()
            return {"eth_call": hex(5_000_000), "eth_getBalance": hex(10**15)}[metodo]

        def taxa_base(self):
            return 1_000_000

    s = testar_compra.saldos(amb.carteira, Rede())
    assert s == {"usdc": 5_000_000, "eth": 10**15, "usdcMinimo": 45_000, "ethMinimo": 600_000_000_000}
