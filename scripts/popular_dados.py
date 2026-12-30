"""Cadastra os medicamentos e as farmácias de demonstração. Pode ser repetido.

    python scripts/popular_dados.py

O estoque de casa não entra aqui: ele é informado pelo paciente ao criar a autorização.

Cada farmácia recebe USDC de teste em um endereço próprio. Por padrão, é um endereço
sem dono, que só recebe. Para usar uma carteira sua:

    python scripts/popular_dados.py --recebimento-alfa 0x... --recebimento-beta 0x...
"""

import argparse
import re

from saidas import ler_saidas, saida, tabelas

from continuo.compras.evm import keccak256

_LOSARTANA = {
    "principioAtivo": "losartana potassica",
    "forma": "comprimido",
    "quantidade": 30,
    "generico": True,
    "retencaoReceita": False,
}
PRODUTOS = [
    {
        **_LOSARTANA,
        "sku": "losartana-50mg-30cp-lab-a",
        "titulo": "Losartana 50 mg, 30 comprimidos",
        "dosagemMg": 50,
        "laboratorio": "Laboratório A",
    },
    {
        **_LOSARTANA,
        "sku": "losartana-50mg-30cp-lab-b",
        "titulo": "Losartana 50 mg, 30 comprimidos",
        "dosagemMg": 50,
        "laboratorio": "Laboratório B",
    },
    # Outra dosagem: existe na farmácia, mas nunca substitui a de 50 mg.
    {
        **_LOSARTANA,
        "sku": "losartana-100mg-30cp-lab-a",
        "titulo": "Losartana 100 mg, 30 comprimidos",
        "dosagemMg": 100,
        "laboratorio": "Laboratório A",
    },
    # Exige retenção de receita: a tela mostra, e o backend sempre bloqueia.
    {
        "sku": "controlado-demo-30cp",
        "titulo": "Medicamento controlado (exemplo bloqueado)",
        "principioAtivo": "exemplo controlado",
        "dosagemMg": 10,
        "forma": "comprimido",
        "quantidade": 30,
        "generico": False,
        "retencaoReceita": True,
        "laboratorio": "Laboratório C",
    },
]
FARMACIAS = {"farmacia-alfa": "Farmácia Alfa", "farmacia-beta": "Farmácia Beta"}


def endereco_sem_dono(farmacia_id: str) -> str:
    """Derivado do nome, e não de uma chave: ninguém consegue gastar o que chegar nele."""
    return "0x" + keccak256(f"continuo:recebimento:{farmacia_id}".encode())[-20:].hex()


def cadastrar(tabelas: dict, urls: dict[str, str], recebimentos: dict[str, str | None]) -> None:
    farmacias = []
    for farmacia_id, nome in FARMACIAS.items():
        endereco = recebimentos.get(farmacia_id) or endereco_sem_dono(farmacia_id)
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", endereco):
            raise SystemExit(f"Endereço inválido para {farmacia_id}: {endereco}")
        farmacias.append(
            {
                "farmaciaId": farmacia_id,
                "nome": nome,
                "urlBase": urls[farmacia_id].rstrip("/"),
                "enderecoRecebimento": endereco,
            }
        )
    for produto in PRODUTOS:
        tabelas["produtos"].put_item(Item=produto)
    for farmacia in farmacias:
        tabelas["farmacias"].put_item(Item=farmacia)


def principal() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recebimento-alfa")
    parser.add_argument("--recebimento-beta")
    opcoes = parser.parse_args()

    saidas = ler_saidas()
    cadastrar(
        tabelas(saidas),
        {
            "farmacia-alfa": saida(saidas, "Frente3UrlFarmaciaAlfa"),
            "farmacia-beta": saida(saidas, "Frente3UrlFarmaciaBeta"),
        },
        {"farmacia-alfa": opcoes.recebimento_alfa, "farmacia-beta": opcoes.recebimento_beta},
    )
    print(f"{len(PRODUTOS)} medicamentos e {len(FARMACIAS)} farmácias cadastrados.")


if __name__ == "__main__":
    principal()
