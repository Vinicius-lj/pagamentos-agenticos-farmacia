"""Nomes e endereços criados pelo deploy, lidos da própria AWS.

Funciona em qualquer computador com acesso à conta, e não só no de quem fez o deploy.
"""

import sys
from pathlib import Path

import boto3

REGIAO = "us-east-1"
TABELAS = ("Mandatos", "Produtos", "Farmacias", "Estoques")

sys.path.insert(0, str(Path(__file__).parents[1] / "backend" / "src"))
if hasattr(sys.stdout, "reconfigure"):
    # O terminal do Windows nem sempre usa UTF-8.
    sys.stdout.reconfigure(encoding="utf-8")


def ler_saidas(cloudformation=None) -> dict[str, str]:
    cloudformation = cloudformation or boto3.client("cloudformation", region_name=REGIAO)
    (stack,) = cloudformation.describe_stacks(StackName="Continuo")["Stacks"]
    return {s["OutputKey"]: s["OutputValue"] for s in stack.get("Outputs", [])}


def saida(saidas: dict[str, str], nome: str) -> str:
    """O CDK acrescenta 8 caracteres ao nome das saídas que ficam dentro de um construct."""
    achadas = [v for k, v in saidas.items() if k == nome or (k.startswith(nome) and len(k) == len(nome) + 8)]
    if len(achadas) != 1:
        raise SystemExit(f"Saída {nome} não encontrada. O deploy da versão atual da main já foi feito?")
    return achadas[0]


def tabelas(saidas: dict[str, str]) -> dict:
    banco = boto3.resource("dynamodb", region_name=REGIAO)
    return {nome.lower(): banco.Table(saida(saidas, f"DadosTabela{nome}")) for nome in TABELAS}
