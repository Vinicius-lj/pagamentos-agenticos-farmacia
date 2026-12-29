"""Muda uma oferta para a demonstração, sem novo deploy.

    python scripts/ajustar_farmacia.py <tabela> <sku> --preco 5200
    python scripts/ajustar_farmacia.py <tabela> <sku> --indisponivel
    python scripts/ajustar_farmacia.py <tabela> <sku> --perder-confirmacao
    python scripts/ajustar_farmacia.py <tabela> <sku>            (volta ao padrão)
"""

import argparse
import sys
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).parents[1] / "backend" / "src"))

from continuo.farmacias.repositorio import Repositorio  # noqa: E402

parser = argparse.ArgumentParser()
parser.add_argument("tabela", help="nome da tabela, na saída do cdk deploy")
parser.add_argument("sku")
parser.add_argument("--preco", type=int, help="em centavos")
parser.add_argument("--prazo", type=int, help="em dias")
parser.add_argument("--indisponivel", action="store_true")
parser.add_argument("--perder-confirmacao", action="store_true")
opcoes = parser.parse_args()

campos = {}
if opcoes.preco is not None:
    campos["precoCentavos"] = opcoes.preco
if opcoes.prazo is not None:
    campos["prazoEntregaDias"] = opcoes.prazo
if opcoes.indisponivel:
    campos["disponivel"] = False
if opcoes.perder_confirmacao:
    campos["perderConfirmacao"] = True

tabela = boto3.resource("dynamodb", region_name="us-east-1").Table(opcoes.tabela)
Repositorio(tabela).ajustar(opcoes.sku, campos)
print(f"{opcoes.sku}: {campos or 'padrão do catálogo'}")
