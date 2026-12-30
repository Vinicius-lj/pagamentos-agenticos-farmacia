"""Serviço de Compras SIMULADO, enquanto o da frente 2 não fica pronto.

Aplica regras simplificadas a cenários fixos. Não assina, não paga e não grava nada.
"""

from typing import Any

from continuo.contexto import (
    aviso_de_preco_alto,
    chega_a_tempo,
    dias_de_estoque,
    pode_aguardar,
    variacao_percentual,
)
from continuo.contratos import Sessao

LIMITE_CENTAVOS = 4500
ULTIMA_COMPRA = {"laboratorio": "Laboratório A", "totalCentavos": 3800}
PREFERENCIA = "Prefiro o mesmo laboratório, mas troco se a diferença for grande."


def _oferta(opcao: str, laboratorio: str, farmacia: str, total: int, prazo: int) -> dict:
    return {
        "opcaoId": opcao,
        "laboratorio": laboratorio,
        "farmacia": farmacia,
        "totalCentavos": total,
        "prazoEntregaDias": prazo,
    }


_HABITUAIS = [
    _oferta("op_1", "Laboratório A", "Farmácia Alfa", 3800, 5),
    _oferta("op_2", "Laboratório B", "Farmácia Beta", 4300, 1),
]
# Os quatro primeiros são os contextos descritos no README. Os outros testam a decisão de esperar.
CENARIOS: dict[str, dict[str, Any]] = {
    "estoque-folgado": {"comprimidos": 12, "ofertas": _HABITUAIS},
    "estoque-curto": {"comprimidos": 2, "ofertas": _HABITUAIS},
    "preco-alto": {
        "comprimidos": 12,
        "ofertas": [
            _oferta("op_1", "Laboratório A", "Farmácia Alfa", 4500, 5),
            _oferta("op_2", "Laboratório B", "Farmácia Beta", 4490, 5),
        ],
    },
    "acima-do-limite": {
        "comprimidos": 2,
        "ofertas": [
            _oferta("op_1", "Laboratório A", "Farmácia Alfa", 5200, 1),
            _oferta("op_2", "Laboratório B", "Farmácia Beta", 4900, 1),
        ],
    },
    # Caro, mas esperar deixaria o paciente sem remédio.
    "preco-alto-sem-folga": {
        "comprimidos": 5,
        "ofertas": [
            _oferta("op_1", "Laboratório A", "Farmácia Alfa", 4450, 4),
            _oferta("op_2", "Laboratório B", "Farmácia Beta", 4490, 4),
        ],
    },
    # Há tempo de sobra, mas uma das opções subiu pouco.
    "preco-pouco-alto": {
        "comprimidos": 14,
        "ofertas": [
            _oferta("op_1", "Laboratório A", "Farmácia Alfa", 4200, 3),
            _oferta("op_2", "Laboratório B", "Farmácia Beta", 4450, 3),
        ],
    },
}


class ComprasSimuladas:
    """O mandateId escolhe o cenário, no formato `demo-<cenario>`."""

    def executar(self, operacao: str, sessao: Sessao, argumentos: dict[str, Any]) -> dict[str, Any]:
        cenario = CENARIOS[sessao.mandateId.removeprefix("demo-")]
        estoque = dias_de_estoque(cenario["comprimidos"], consumo_diario=1)
        permitidas = [o for o in cenario["ofertas"] if o["totalCentavos"] <= LIMITE_CENTAVOS]

        if operacao == "consultar_contexto":
            return {"diasDeEstoque": estoque, "ultimaCompra": ULTIMA_COMPRA, "preferencia": PREFERENCIA}
        if operacao == "listar_opcoes":
            opcoes = [
                o
                | {
                    "chegaATempo": chega_a_tempo(o["prazoEntregaDias"], estoque),
                    "variacaoPercentual": variacao_percentual(
                        o["totalCentavos"], ULTIMA_COMPRA["totalCentavos"]
                    ),
                }
                for o in permitidas
            ]
            if not opcoes:
                return {"opcoes": [], "motivo": "ACIMA_DO_LIMITE"}
            return {"opcoes": opcoes} | aviso_de_preco_alto(opcoes, estoque)
        if operacao == "propor_compra":
            if argumentos["opcaoId"] not in {o["opcaoId"] for o in permitidas}:
                return {"situacao": "REJEITADA", "motivo": "OPCAO_NAO_PERMITIDA"}
            return {"situacao": "SIMULADA", "encerraCiclo": True}
        if operacao == "aguardar":
            prazos = [o["prazoEntregaDias"] for o in permitidas]
            if not pode_aguardar(argumentos["dias"], estoque, prazos):
                return {"situacao": "REJEITADA", "motivo": "ESTOQUE_PODE_ACABAR"}
            return {"situacao": "AGENDADA", "encerraCiclo": True}
        if operacao == "devolver_ao_usuario":
            return {"situacao": "AGUARDANDO_PACIENTE", "encerraCiclo": True}
        raise ValueError(operacao)


def handler(evento, contexto):
    return ComprasSimuladas().executar(
        evento["operacao"], Sessao(**evento["sessao"]), evento["argumentos"]
    )
