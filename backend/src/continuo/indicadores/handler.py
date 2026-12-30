"""Lambda de indicadores agregados para o painel da operadora.

Entrega o resultado simulado já protegido por supressão primária e complementar.
Exige token válido do Cognito pertencente ao grupo `operadora`.
"""

import copy
import json
from pathlib import Path
from typing import Any

from continuo.http import responder
from continuo.identidade import usuario_do
from continuo.indicadores.privacidade import proteger_grupos

CAMINHO_RESULTADO_SIMULADO = Path(__file__).with_name("resultado_simulado.json")


def carregar_resultado_simulado(caminho: Path = CAMINHO_RESULTADO_SIMULADO) -> dict[str, Any]:
    with caminho.open("r", encoding="utf-8") as arquivo:
        return json.load(arquivo)


def montar_resposta_indicadores(dados: dict[str, Any]) -> dict[str, Any]:
    """Garante que os grupos regionais passem pela regra de privacidade antes do envio."""
    payload = copy.deepcopy(dados)
    regioes_origem = payload.pop("regioesBrutas", None)
    if regioes_origem is None:
        regioes_origem = payload.get("regioes", [])
    payload["regioes"] = proteger_grupos(regioes_origem)
    # Remove contagens brutas das hipóteses para não vazar grupos ocultados na resposta da API.
    if isinstance(payload.get("hipoteses"), dict):
        payload["hipoteses"].pop("regioesBase", None)
    return payload


def handler(evento: dict[str, Any], contexto: Any) -> dict[str, Any]:
    """`GET /operadora/indicadores`: somente para usuários do grupo `operadora`."""
    try:
        usuario = usuario_do(evento)
    except (KeyError, TypeError, ValueError):
        return responder(401, {"erro": "Autenticação obrigatória."})

    if "operadora" not in usuario.grupos:
        return responder(403, {"erro": "Acesso restrito à operadora."})

    dados = carregar_resultado_simulado()
    return responder(200, montar_resposta_indicadores(dados))
