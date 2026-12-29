"""Ponto de entrada do agente no Bedrock AgentCore Runtime."""

import os

import boto3
from bedrock_agentcore import BedrockAgentCoreApp
from strands.models import BedrockModel
from strands.tools.mcp import MCPClient

from continuo.agente.assinatura_aws import AssinaturaAWS
from continuo.agente.comprador import executar_ciclo

app = BedrockAgentCoreApp()


@app.entrypoint
def iniciar(pedido: dict) -> dict:
    regiao = os.environ.get("AWS_REGION", "us-east-1")
    mcp = MCPClient(
        url=os.environ["MCP_URL"],
        headers={"x-continuo-sessao": pedido["sessao"]},
        auth_provider=AssinaturaAWS(boto3.Session(), regiao),
    )
    return executar_ciclo(mcp, BedrockModel(model_id=os.environ["MODELO_ID"], region_name=regiao))


if __name__ == "__main__":
    app.run()
