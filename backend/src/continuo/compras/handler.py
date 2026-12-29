"""Entradas Lambda. São chamadas por outras Lambdas, com permissão no IAM, e nunca pela internet."""

import json
import os
from functools import lru_cache

import boto3

from continuo.compras.ap2 import ChaveKms
from continuo.compras.lojas import Lojas
from continuo.compras.pagamento import Carteira, RedeDePagamento
from continuo.compras.reconciliacao import Reconciliador
from continuo.compras.repositorio import Repositorio
from continuo.compras.servico import Chaves, ServicoDeCompras
from continuo.contratos import Sessao

TABELAS = ("mandatos", "produtos", "farmacias", "estoques", "compras", "excecoes", "eventos")


@lru_cache(maxsize=1)
def criar_servico() -> ServicoDeCompras:
    kms = boto3.client("kms")
    return ServicoDeCompras(
        repo=Repositorio(
            boto3.resource("dynamodb"), {t: os.environ[f"TABELA_{t.upper()}"] for t in TABELAS}
        ),
        lojas=Lojas(),
        rede=RedeDePagamento(os.environ.get("RPC_URL", "https://sepolia.base.org")),
        chaves=Chaves(
            *(ChaveKms(kms, os.environ[f"CHAVE_{c}_ID"]) for c in ("PLATAFORMA", "AGENTE", "FARMACIA"))
        ),
        carteira=Carteira(kms, os.environ["CHAVE_CARTEIRA_ID"]),
    )


def handler(evento, contexto):
    """{"operacao": ..., "sessao": {...}, "argumentos": {...}}, como em `continuo.contratos`."""
    servico, operacao = criar_servico(), evento["operacao"]
    argumentos = evento.get("argumentos") or {}
    # Estas duas não são ferramentas do agente. O servidor MCP não as repassa.
    if operacao == "executar_aprovacao":
        return servico.executar_aprovacao(argumentos["excecaoId"])
    if operacao == "consultar_compra":
        return servico.consultar_compra(
            argumentos["userId"], argumentos["mandateId"], argumentos["ciclo"]
        )
    return servico.executar(operacao, Sessao(**evento["sessao"]), argumentos)


def _iniciar_ciclo(mandate_id: str, ciclo: str) -> None:
    boto3.client("lambda").invoke(
        FunctionName=os.environ["FUNCAO_INICIADOR"],
        InvocationType="Event",
        Payload=json.dumps({"mandateId": mandate_id, "ciclo": ciclo}).encode(),
    )


def reconciliar(evento, contexto):
    iniciar = _iniciar_ciclo if os.environ.get("FUNCAO_INICIADOR") else None
    return Reconciliador(criar_servico(), iniciar).executar()
