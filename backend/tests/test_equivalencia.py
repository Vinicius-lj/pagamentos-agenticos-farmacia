import pytest
from ambiente import MANDATO, PRODUTO

from continuo.compras.ap2 import verificar_abertos
from continuo.compras.modelos import Bloqueio, Motivo
from continuo.compras.regras import ler_mandato, verificar_produto


@pytest.fixture
def motivo(amb):
    """Motivo do bloqueio do produto, ou None se ele for aceito."""

    def verificar(regras=None, **produto):
        amb.gravar_mandato(regras)
        mandato = ler_mandato(*verificar_abertos(amb.repo.mandato(MANDATO), amb.chave["plataforma"]))
        try:
            verificar_produto(mandato, {**PRODUTO, **produto})
        except Bloqueio as b:
            return b.motivo

    return verificar


def test_aceita_equivalente_ignorando_acento_e_caixa(motivo):
    assert motivo(principioAtivo="  LOSARTANA   Potássica ") is None


@pytest.mark.parametrize(
    "diferenca",
    [
        {"principioAtivo": "losartana"},
        {"principioAtivo": "losartana potassica + hidroclorotiazida"},
        {"dosagemMg": 100},
        {"dosagemMg": 5},
        {"dosagemMg": "50"},
        {"forma": "capsula"},
        {"quantidade": 60},
        {"sku": "losartana-50mg-30cp-lab-c"},
    ],
)
def test_bloqueia_qualquer_diferenca(motivo, diferenca):
    assert motivo(**diferenca) == Motivo.PRODUTO_NAO_EQUIVALENTE


@pytest.mark.parametrize(
    "campo", ["principioAtivo", "dosagemMg", "forma", "quantidade", "generico", "retencaoReceita"]
)
@pytest.mark.parametrize("valor", [None, ""])
def test_cadastro_incompleto_bloqueia(motivo, campo, valor):
    assert motivo(**{campo: valor}) == Motivo.PRODUTO_NAO_EQUIVALENTE


def test_regra_de_generico(motivo):
    assert motivo({"aceitaGenerico": False}) == Motivo.GENERICO_NAO_ACEITO
    assert motivo({"aceitaGenerico": False}, generico=False) is None


def test_retencao_de_receita_sempre_bloqueia(motivo):
    assert motivo(retencaoReceita=True) == Motivo.EXIGE_RETENCAO_DE_RECEITA
