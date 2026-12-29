"""Ferramentas que o agente enxerga.

Nenhuma aceita preço, valor, destinatário, carteira, mandato ou ciclo.
"""

from typing import Any

_TEXTO = {"type": "string", "minLength": 1, "maxLength": 500}


def _ferramenta(nome: str, descricao: str, leitura: bool = False, **campos: dict) -> dict:
    return {
        "name": nome,
        "description": descricao,
        "inputSchema": {
            "type": "object",
            "properties": campos,
            "required": list(campos),
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": leitura},
    }


FERRAMENTAS = [
    _ferramenta(
        "consultar_contexto",
        "Informa os dias de estoque em casa, a última compra, a preferência do paciente e, "
        "se houver, a mensagem dele. Use antes de decidir.",
        leitura=True,
    ),
    _ferramenta(
        "listar_opcoes",
        "Lista as ofertas permitidas pela autorização, com preço total, prazo e se chegam antes "
        "de o estoque acabar. Se a lista vier vazia, informa o motivo.",
        leitura=True,
    ),
    _ferramenta(
        "propor_compra",
        "Propõe a compra de uma opção da lista. O sistema confere tudo de novo e pode rejeitar. "
        "A justificativa será mostrada ao paciente.",
        opcaoId={**_TEXTO, "maxLength": 100},
        justificativa=_TEXTO,
    ),
    _ferramenta(
        "aguardar",
        "Não compra agora e agenda nova consulta daqui a alguns dias. É recusada se o estoque "
        "puder acabar. O motivo será mostrado ao paciente.",
        dias={"type": "integer", "minimum": 1, "maximum": 30},
        motivo=_TEXTO,
    ),
    _ferramenta(
        "devolver_ao_usuario",
        "Encerra sem comprar e pede que o paciente decida. O motivo será mostrado a ele.",
        motivo=_TEXTO,
    ),
]

_POR_NOME = {f["name"]: f for f in FERRAMENTAS}


def erro_nos_argumentos(nome: str, argumentos: Any) -> str | None:
    """Confere os argumentos com o esquema publicado. O modelo pode não segui-lo."""
    if nome not in _POR_NOME:
        return "ferramenta desconhecida"
    if not isinstance(argumentos, dict):
        return "argumentos devem ser um objeto"
    campos = _POR_NOME[nome]["inputSchema"]["properties"]
    if extras := set(argumentos) - set(campos):
        return f"argumentos não aceitos: {', '.join(sorted(extras))}"
    for campo, regra in campos.items():
        if campo not in argumentos:
            return f"falta o argumento {campo}"
        valor = argumentos[campo]
        if regra["type"] == "string":
            if not isinstance(valor, str) or not regra["minLength"] <= len(valor.strip()) <= regra["maxLength"]:
                return f"{campo} deve ser um texto de até {regra['maxLength']} caracteres"
        elif type(valor) is not int or not regra["minimum"] <= valor <= regra["maximum"]:
            return f"{campo} deve ser um número inteiro de {regra['minimum']} a {regra['maximum']}"
    return None
