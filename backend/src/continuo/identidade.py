"""Quem está chamando a API, segundo o token que o API Gateway já conferiu."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from continuo.http import responder

# Tempo entre confirmar com senha e código e concluir uma assinatura.
VALIDADE_DA_CONFIRMACAO = timedelta(minutes=5)


@dataclass(frozen=True)
class Usuario:
    id: str
    grupos: frozenset[str]
    entrou_em: datetime

    def confirmou_depois_de(self, momento: datetime, agora: datetime) -> bool:
        """O login pede sempre o segundo fator, e renovar o token não muda `entrou_em`."""
        # O token só guarda segundos inteiros.
        inicio = momento.replace(microsecond=0)
        return self.entrou_em >= inicio and agora - self.entrou_em <= VALIDADE_DA_CONFIRMACAO


def usuario_do(evento: dict) -> Usuario:
    """Nunca usar um `userId` vindo do corpo ou do endereço da requisição."""
    dados = evento["requestContext"]["authorizer"]["jwt"]["claims"]
    return Usuario(
        id=dados["sub"],
        # O API Gateway entrega a lista de grupos como texto: "[paciente operadora]".
        grupos=frozenset(dados.get("cognito:groups", "").strip("[]").replace(",", " ").split()),
        entrou_em=datetime.fromtimestamp(int(dados["auth_time"]), UTC),
    )


def handler(evento, contexto):
    """`GET /eu`: confirma que o login funciona e informa o perfil."""
    usuario = usuario_do(evento)
    return responder(200, {"userId": usuario.id, "grupos": sorted(usuario.grupos)})
