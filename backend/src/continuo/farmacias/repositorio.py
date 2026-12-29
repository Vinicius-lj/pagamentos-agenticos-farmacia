"""Ofertas e pedidos de uma farmácia no DynamoDB."""

import json
from typing import Any

from botocore.exceptions import ClientError


class Repositorio:
    """Guarda cada registro como JSON, com a situação à parte para as condições."""

    def __init__(self, tabela: Any):
        self._tabela = tabela

    def _ler(self, pk: str) -> dict | None:
        item = self._tabela.get_item(Key={"pk": pk}, ConsistentRead=True).get("Item")
        return json.loads(item["dados"]) if item else None

    def ajuste(self, sku: str) -> dict:
        """Mudanças feitas para a demonstração, como preço ou falta de estoque."""
        return self._ler(f"SKU#{sku}") or {}

    def ajustar(self, sku: str, campos: dict) -> None:
        self._tabela.put_item(Item={"pk": f"SKU#{sku}", "dados": json.dumps(campos)})

    def salvar_oferta(self, oferta: dict, expira_em: int) -> None:
        self._tabela.put_item(
            Item={"pk": f"OFERTA#{oferta['ofertaId']}", "dados": json.dumps(oferta), "expiraEm": expira_em}
        )

    def obter_oferta(self, oferta_id: str) -> dict | None:
        return self._ler(f"OFERTA#{oferta_id}")

    def obter_pedido(self, referencia: str) -> dict | None:
        return self._ler(f"PEDIDO#{referencia}")

    def gravar_pedido(self, pedido: dict, situacoes_anteriores: list[str], aceita_novo: bool = False) -> bool:
        """Grava somente se a situação atual for uma das esperadas."""
        valores = {f":s{i}": s for i, s in enumerate(situacoes_anteriores)}
        condicoes = [f"situacao = {nome}" for nome in valores]
        if aceita_novo:
            condicoes.append("attribute_not_exists(pk)")
        argumentos: dict[str, Any] = {
            "Item": {
                "pk": f"PEDIDO#{pedido['referencia']}",
                "situacao": pedido["situacao"],
                "dados": json.dumps(pedido),
            },
            "ConditionExpression": " OR ".join(condicoes),
        }
        if valores:
            argumentos["ExpressionAttributeValues"] = valores
        try:
            self._tabela.put_item(**argumentos)
        except ClientError as erro:
            if erro.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True
