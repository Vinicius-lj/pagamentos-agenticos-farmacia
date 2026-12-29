"""Combinados entre a frente 3 e as frentes 1 e 2.

Mudanças aqui afetam mais de uma frente e precisam ser avisadas à equipe.
"""

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Protocol

# Pagamento em testnet.
REDE = "eip155:84532"  # Base Sepolia
USDC = "0x036CbD53842c5426634e7929541eC2318f3dCF7e"
USDC_DOMINIO = {"name": "USDC", "version": "2"}
# Conversão fixa de demonstração: R$ 1,00 = 0,001 USDC, que tem 6 casas decimais.
UNIDADES_POR_CENTAVO = 10


def valor_do_pagamento(centavos: int) -> int:
    """Converte reais, em centavos, para a menor unidade do USDC."""
    return centavos * UNIDADES_POR_CENTAVO


def referencia_do_ciclo(mandate_id: str, ciclo: str) -> str:
    """Identifica o pedido na farmácia sem revelar o mandato."""
    return hashlib.sha256(f"{mandate_id}#{ciclo}".encode()).hexdigest()


def nonce_do_pagamento(referencia: str) -> str:
    """Nonce da autorização EIP-3009.

    Repetir o ciclo repete o nonce, e o contrato do USDC só o aceita uma vez.
    Também é por ele que se encontra na testnet um pagamento sem confirmação.
    """
    return "0x" + hashlib.sha256(f"continuo:pagamento:{referencia}".encode()).hexdigest()


@dataclass(frozen=True)
class Sessao:
    """A que mandato e ciclo o agente está preso. Nunca vem do modelo."""

    mandateId: str
    ciclo: str


class ServicoDeCompras(Protocol):
    """O que o servidor MCP espera da frente 2.

    Operações e argumentos:
      consultar_contexto    {}
      listar_opcoes         {}
      propor_compra         {opcaoId, justificativa}
      aguardar              {dias, motivo}
      devolver_ao_usuario   {motivo}

    A resposta é um objeto JSON. `encerraCiclo: true` indica que o agente não tem
    mais nada a fazer, inclusive quando o pagamento ficou incerto.
    Se já houver compra em andamento no ciclo, qualquer ação devolve o estado dela, com
    `encerraCiclo: true`: a chamada anterior pode ter pago sem que a resposta chegasse.
    Toda regra é verificada aqui, sem confiar no que o agente informou.
    """

    def executar(self, operacao: str, sessao: Sessao, argumentos: dict[str, Any]) -> dict[str, Any]: ...


class ErroDeCompras(Exception):
    pass


class ComprasViaLambda:
    """Chama a Lambda da frente 2 com {operacao, sessao, argumentos}."""

    def __init__(self, nome_da_funcao: str, cliente: Any):
        self._funcao = nome_da_funcao
        self._cliente = cliente

    def executar(self, operacao: str, sessao: Sessao, argumentos: dict[str, Any]) -> dict[str, Any]:
        resposta = self._cliente.invoke(
            FunctionName=self._funcao,
            Payload=json.dumps(
                {"operacao": operacao, "sessao": asdict(sessao), "argumentos": argumentos}
            ).encode(),
        )
        conteudo = json.loads(resposta["Payload"].read())
        if resposta.get("FunctionError") or not isinstance(conteudo, dict):
            raise ErroDeCompras("o Serviço de Compras falhou")
        return conteudo
