"""Rotas do paciente. O API Gateway já conferiu o token antes de chegar aqui."""

import json
import os
from functools import lru_cache

import boto3

from continuo.compras.ap2 import ChaveKms
from continuo.compras.repositorio import Repositorio
from continuo.http import corpo_texto, responder
from continuo.identidade import usuario_do
from continuo.mandatos.pedido import PedidoInvalido
from continuo.mandatos.servico import Recusado, ServicoDeMandatos

TABELAS = ("mandatos", "produtos", "farmacias", "estoques", "compras", "excecoes", "eventos")
MAX_MENSAGEM = 500


@lru_cache(maxsize=1)
def criar_servico() -> ServicoDeMandatos:
    banco, kms = boto3.resource("dynamodb"), boto3.client("kms")
    nomes = {t: os.environ[f"TABELA_{t.upper()}"] for t in TABELAS}
    return ServicoDeMandatos(
        Repositorio(banco, nomes),
        {t: banco.Table(nome) for t, nome in nomes.items()},
        ChaveKms(kms, os.environ["CHAVE_PLATAFORMA_ID"]),
        ChaveKms(kms, os.environ["CHAVE_AGENTE_ID"]),
    )


class Funcoes:
    """As outras Lambdas que este serviço pode chamar."""

    def __init__(self, cliente, compras: str, iniciador: str | None):
        self._cliente, self._compras, self._iniciador = cliente, compras, iniciador

    def _enviar(self, funcao: str, dados: dict) -> None:
        self._cliente.invoke(
            FunctionName=funcao, InvocationType="Event", Payload=json.dumps(dados).encode()
        )

    def executar_aprovacao(self, excecao_id: str) -> None:
        """Sem esperar: o pagamento pode passar dos 30 segundos do API Gateway."""
        dados = {"operacao": "executar_aprovacao", "argumentos": {"excecaoId": excecao_id}}
        self._enviar(self._compras, dados)

    def consultar_compra(self, user_id: str, mandate_id: str, ciclo: str) -> dict | None:
        argumentos = {"userId": user_id, "mandateId": mandate_id, "ciclo": ciclo}
        resposta = self._cliente.invoke(
            FunctionName=self._compras,
            Payload=json.dumps({"operacao": "consultar_compra", "argumentos": argumentos}).encode(),
        )
        if "FunctionError" in resposta:
            raise RuntimeError("O Serviço de Compras falhou ao consultar.")
        return json.loads(resposta["Payload"].read())

    def iniciar_agente(self, mandate_id: str, ciclo: str, mensagem: str | None) -> None:
        if not self._iniciador:
            raise Recusado(503, "AGENTE_INDISPONIVEL", "O agente ainda não foi publicado.")
        dados = {"mandateId": mandate_id, "ciclo": ciclo}
        self._enviar(self._iniciador, dados | ({"mensagem": mensagem} if mensagem else {}))


def _corpo(evento: dict) -> dict:
    try:
        corpo = json.loads(corpo_texto(evento) or "{}")
    except ValueError:
        corpo = None
    if not isinstance(corpo, dict):
        raise Recusado(400, "PEDIDO_INVALIDO", "Pedido inválido.")
    return corpo


def _texto(corpo: dict, campo: str) -> str:
    valor = corpo.get(campo)
    if not isinstance(valor, str) or not valor:
        raise Recusado(400, "PEDIDO_INVALIDO", f"Informe {campo}.")
    return valor


def _mensagem(corpo: dict) -> str | None:
    mensagem = corpo.get("mensagem")
    if mensagem is None:
        return None
    if not isinstance(mensagem, str) or len(mensagem) > MAX_MENSAGEM:
        raise Recusado(400, "PEDIDO_INVALIDO", f"A mensagem deve ter até {MAX_MENSAGEM} caracteres.")
    return mensagem.strip() or None


def atender(evento: dict, servico: ServicoDeMandatos, funcoes: Funcoes) -> dict:
    usuario = usuario_do(evento)
    if "paciente" not in usuario.grupos:
        return responder(403, {"codigo": "SEM_PERMISSAO", "mensagem": "Acesso só para pacientes."})
    try:
        corpo = _corpo(evento)
        parametros = evento.get("pathParameters") or {}
        return responder(*_rotear(evento["routeKey"], parametros, corpo, usuario, servico, funcoes))
    except Recusado as r:
        return responder(r.status, {"codigo": r.codigo, "mensagem": r.mensagem})
    except PedidoInvalido as p:
        return responder(400, {"codigo": "PEDIDO_INVALIDO", "mensagem": str(p)})


def _rotear(rota, parametros, corpo, usuario, servico, funcoes) -> tuple[int, dict]:
    mandate_id = parametros.get("mandateId")
    match rota:
        case "GET /catalogo":
            return 200, servico.catalogo()
        case "GET /painel":
            return 200, servico.painel(usuario)
        case "POST /mandatos":
            return 201, servico.rascunhar(usuario, corpo)
        case "POST /mandatos/{mandateId}/assinatura":
            return 200, servico.assinar(usuario, mandate_id, _texto(corpo, "resumo"))
        case "POST /mandatos/{mandateId}/revogacao":
            return 200, servico.revogar(usuario, mandate_id)
        case "POST /mandatos/{mandateId}/mensagens":
            ciclo, mensagem = servico.ciclo_para_mensagem(usuario, mandate_id), _mensagem(corpo)
            funcoes.iniciar_agente(mandate_id, ciclo, mensagem)
            return 202, {"mandateId": mandate_id, "ciclo": ciclo}
        case "GET /mandatos/{mandateId}/compras/{ciclo}":
            compra = funcoes.consultar_compra(usuario.id, mandate_id, parametros["ciclo"])
            if compra is None:
                raise Recusado(404, "NAO_ENCONTRADO", "Não encontramos esse registro.")
            return 200, compra
        # O identificador da exceção tem '#' e '|', por isso vai no corpo e não no endereço.
        case "POST /excecoes/revisao":
            return 200, servico.revisar_excecao(usuario, _texto(corpo, "excecaoId"))
        case "POST /excecoes/aprovacao":
            excecao_id = _texto(corpo, "excecaoId")
            resultado = servico.aprovar(usuario, excecao_id, corpo.get("valorCentavos"))
            funcoes.executar_aprovacao(excecao_id)
            return 202, resultado
        case "POST /excecoes/recusa":
            servico.recusar(usuario, _texto(corpo, "excecaoId"))
            return 200, {"situacao": "RECUSADA"}
    return 404, {"codigo": "NAO_ENCONTRADO", "mensagem": "Rota não encontrada."}


def handler(evento, contexto):
    funcoes = Funcoes(
        boto3.client("lambda"), os.environ["FUNCAO_COMPRAS"], os.environ.get("FUNCAO_INICIADOR")
    )
    return atender(evento, criar_servico(), funcoes)


def agendar(evento, contexto):
    """Rotina horária: marca a próxima consulta de quem ficou sem uma."""
    return {"agendados": len(criar_servico().agendar_proximas())}
