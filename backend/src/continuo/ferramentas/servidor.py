"""Servidor MCP sem estado, em uma Lambda.

Implementa a parte do transporte Streamable HTTP usada aqui: cada POST traz uma
mensagem JSON-RPC e recebe uma resposta JSON.
"""

import json
import logging
import os
from functools import lru_cache
from typing import Any

import boto3
from botocore.config import Config

from continuo.contratos import ComprasViaLambda, ServicoDeCompras
from continuo.ferramentas.definicoes import FERRAMENTAS, erro_nos_argumentos
from continuo.ferramentas.sessoes import Sessoes
from continuo.http import cabecalho, corpo_texto, responder

log = logging.getLogger(__name__)

CABECALHO_SESSAO = "x-continuo-sessao"
# Abaixo dos 28 segundos desta Lambda, para que uma compra demorada vire uma resposta ao agente.
# Sem repetição automática: consultar de novo já devolve o estado da compra em andamento.
ESPERA_POR_COMPRAS = Config(connect_timeout=2, read_timeout=22, retries={"total_max_attempts": 1})
VERSOES = ("2025-11-25", "2025-06-18", "2025-03-26")


def _erro(id_: Any, codigo: int, mensagem: str) -> dict:
    return {"jsonrpc": "2.0", "id": id_, "error": {"code": codigo, "message": mensagem}}


def _conteudo(resultado: dict, erro: bool = False) -> dict:
    texto = json.dumps(resultado, ensure_ascii=False)
    return {"content": [{"type": "text", "text": texto}], "isError": erro}


class ServidorMCP:
    def __init__(self, sessoes: Sessoes, compras: ServicoDeCompras):
        self._sessoes = sessoes
        self._compras = compras

    def atender(self, evento: dict) -> dict:
        if evento["requestContext"]["http"]["method"] != "POST":
            return responder(405, cabecalhos={"allow": "POST"})
        token = cabecalho(evento, CABECALHO_SESSAO)
        aberta = self._sessoes.buscar(token) if token else None
        if aberta is None:
            return responder(401, {"erro": "sessao_invalida"})

        try:
            mensagem = json.loads(corpo_texto(evento))
        except ValueError:
            return responder(400, _erro(None, -32700, "JSON inválido"))
        if not isinstance(mensagem, dict) or not isinstance(mensagem.get("method"), str):
            return responder(400, _erro(None, -32600, "mensagem inválida"))
        if "id" not in mensagem:
            return responder(202)

        id_, metodo = mensagem["id"], mensagem["method"]
        parametros = mensagem.get("params")
        if not isinstance(parametros, dict):
            parametros = {}
        if metodo == "initialize":
            pedida = parametros.get("protocolVersion")
            resultado = {
                "protocolVersion": pedida if pedida in VERSOES else VERSOES[0],
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "continuo-compras", "version": "0.1.0"},
            }
        elif metodo == "ping":
            resultado = {}
        elif metodo == "tools/list":
            resultado = {"tools": FERRAMENTAS}
        elif metodo == "tools/call":
            resultado = self._chamar(
                token, aberta, str(parametros.get("name")), parametros.get("arguments") or {}
            )
        else:
            return responder(200, _erro(id_, -32601, "método não suportado"))
        return responder(200, {"jsonrpc": "2.0", "id": id_, "result": resultado})

    def _chamar(self, token: str, aberta: Any, nome: str, argumentos: Any) -> dict:
        if erro := erro_nos_argumentos(nome, argumentos):
            return _conteudo({"erro": "ARGUMENTOS_INVALIDOS", "detalhe": erro}, erro=True)
        if aberta.encerrada:
            return _conteudo({"erro": "CICLO_ENCERRADO"}, erro=True)
        try:
            resultado = self._compras.executar(nome, aberta.sessao, argumentos)
        except Exception as erro:
            # Só o tipo do erro: a mensagem poderia conter dados de saúde.
            log.error("falha na operação %s: %s", nome, type(erro).__name__)
            return _conteudo({"erro": "SERVICO_INDISPONIVEL"}, erro=True)
        if resultado.get("encerraCiclo"):
            self._sessoes.encerrar(token)
        if nome == "consultar_contexto" and aberta.mensagem:
            resultado = resultado | {"mensagemDoPaciente": aberta.mensagem}
        return _conteudo(resultado)


@lru_cache(maxsize=1)
def _servidor() -> ServidorMCP:
    return ServidorMCP(
        Sessoes(boto3.resource("dynamodb").Table(os.environ["TABELA_SESSOES"])),
        ComprasViaLambda(os.environ["FUNCAO_COMPRAS"], boto3.client("lambda", config=ESPERA_POR_COMPRAS)),
    )


def handler(evento, contexto):
    return _servidor().atender(evento)
