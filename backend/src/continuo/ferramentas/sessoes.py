"""Sessões que prendem o agente a um único mandato e ciclo.

O token vai no cabeçalho HTTP, e nunca no texto que o modelo lê ou escreve.
"""

import hashlib
import secrets
import time
from dataclasses import dataclass
from typing import Any

from botocore.exceptions import ClientError

from continuo.contratos import Sessao

DURACAO_SEGUNDOS = 15 * 60


@dataclass(frozen=True)
class SessaoAberta:
    sessao: Sessao
    mensagem: str | None
    encerrada: bool


class Sessoes:
    def __init__(self, tabela: Any):
        self._tabela = tabela

    @staticmethod
    def _chave(token: str) -> dict:
        # Quem ler a tabela não consegue usar as sessões.
        return {"pk": hashlib.sha256(token.encode()).hexdigest()}

    def abrir(self, sessao: Sessao, mensagem: str | None = None) -> str:
        token = secrets.token_urlsafe(32)
        item = self._chave(token) | {
            "mandateId": sessao.mandateId,
            "ciclo": sessao.ciclo,
            "encerrada": False,
            "expiraEm": int(time.time()) + DURACAO_SEGUNDOS,
        }
        if mensagem:
            item["mensagem"] = mensagem
        self._tabela.put_item(Item=item)
        return token

    def buscar(self, token: str) -> SessaoAberta | None:
        item = self._tabela.get_item(Key=self._chave(token), ConsistentRead=True).get("Item")
        # O DynamoDB pode demorar a apagar itens vencidos.
        if item is None or item["expiraEm"] <= time.time():
            return None
        return SessaoAberta(
            Sessao(item["mandateId"], item["ciclo"]), item.get("mensagem"), item["encerrada"]
        )

    def encerrar(self, token: str) -> None:
        try:
            self._tabela.update_item(
                Key=self._chave(token),
                UpdateExpression="SET encerrada = :sim",
                ConditionExpression="attribute_exists(pk)",
                ExpressionAttributeValues={":sim": True},
            )
        except ClientError as erro:
            if erro.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
