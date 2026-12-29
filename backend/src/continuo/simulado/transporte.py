"""Liga o cliente MCP real a um handler de Lambda, sem abrir porta de rede."""

from collections.abc import Callable
from contextlib import asynccontextmanager

import httpx2
from mcp.client.streamable_http import streamable_http_client

from continuo.contratos import Sessao
from continuo.ferramentas.servidor import CABECALHO_SESSAO
from continuo.ferramentas.sessoes import SessaoAberta


def transporte_mcp(handler: Callable[[dict], dict], token: str):
    def atender(pedido: httpx2.Request) -> httpx2.Response:
        resposta = handler(
            {
                "headers": dict(pedido.headers),
                "body": pedido.content.decode(),
                "requestContext": {"http": {"method": pedido.method}},
            }
        )
        return httpx2.Response(
            resposta["statusCode"], headers=resposta["headers"], text=resposta.get("body", "")
        )

    @asynccontextmanager
    async def abrir():
        async with (
            httpx2.AsyncClient(
                transport=httpx2.MockTransport(atender), headers={CABECALHO_SESSAO: token}
            ) as cliente,
            streamable_http_client("https://mcp.test/mcp", http_client=cliente) as canais,
        ):
            yield canais

    return abrir


class SessaoUnica:
    """Substitui a tabela de sessões quando não há DynamoDB."""

    def __init__(self, sessao: Sessao, mensagem: str | None = None):
        self._aberta = SessaoAberta(sessao, mensagem, encerrada=False)

    def buscar(self, token: str) -> SessaoAberta:
        return self._aberta

    def encerrar(self, token: str) -> None:
        self._aberta = SessaoAberta(self._aberta.sessao, self._aberta.mensagem, encerrada=True)
