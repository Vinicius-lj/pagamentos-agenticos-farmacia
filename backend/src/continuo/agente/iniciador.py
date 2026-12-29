"""Lambda que inicia o agente para um mandato e ciclo.

Chamada pelo agendamento ou pela API (frente 1), de forma assíncrona:
  {"mandateId": "...", "ciclo": "...", "mensagem": "opcional"}
"""

import json
import os
import uuid
from typing import Any

import boto3
from botocore.config import Config

from continuo.contratos import Sessao
from continuo.ferramentas.sessoes import Sessoes

MAX_MENSAGEM = 500


def iniciar(evento: dict, sessoes: Sessoes, agentcore: Any, arn: str) -> dict:
    mandate_id, ciclo, mensagem = evento.get("mandateId"), evento.get("ciclo"), evento.get("mensagem")
    if not all(isinstance(v, str) and v for v in (mandate_id, ciclo)):
        raise ValueError("mandateId e ciclo são obrigatórios")
    if mensagem is not None and (not isinstance(mensagem, str) or len(mensagem) > MAX_MENSAGEM):
        raise ValueError("mensagem inválida")

    token = sessoes.abrir(Sessao(mandate_id, ciclo), mensagem)
    resposta = agentcore.invoke_agent_runtime(
        agentRuntimeArn=arn,
        # Uma sessão nova por execução: nada é lembrado de outro paciente.
        runtimeSessionId=str(uuid.uuid4()),
        contentType="application/json",
        accept="application/json",
        payload=json.dumps({"sessao": token}).encode(),
    )
    return json.loads(resposta["response"].read())


def handler(evento, contexto):
    return iniciar(
        evento,
        Sessoes(boto3.resource("dynamodb").Table(os.environ["TABELA_SESSOES"])),
        # Sem repetição automática: uma resposta lenta não deve iniciar outro agente.
        boto3.client("bedrock-agentcore", config=Config(read_timeout=290, retries={"max_attempts": 0})),
        os.environ["AGENTE_ARN"],
    )
