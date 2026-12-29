"""Assinatura SigV4 das chamadas do agente ao servidor MCP."""

from collections.abc import Generator
from typing import Any

import httpx
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest


class AssinaturaAWS(httpx.Auth):
    requires_request_body = True

    def __init__(self, sessao: Any, regiao: str, servico: str = "execute-api"):
        self._sessao = sessao
        self._regiao = regiao
        self._servico = servico

    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response, None]:
        # Assina só o necessário: outros cabeçalhos podem mudar no caminho.
        assinavel = AWSRequest(
            method=request.method,
            url=str(request.url),
            data=request.content,
            headers={"host": request.url.netloc.decode()},
        )
        credenciais = self._sessao.get_credentials().get_frozen_credentials()
        SigV4Auth(credenciais, self._servico, self._regiao).add_auth(assinavel)
        for nome in ("Authorization", "X-Amz-Date", "X-Amz-Security-Token"):
            if nome in assinavel.headers:
                request.headers[nome] = assinavel.headers[nome]
        yield request
