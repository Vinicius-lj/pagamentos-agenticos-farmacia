"""Notificações por e-mail ao paciente via Amazon SES.

Regra de privacidade obrigatória: o assunto e o corpo do e-mail NUNCA citam o
medicamento, princípio ativo, dosagem, SKU, laboratório, motivo ou justificativa.
Os detalhes só ficam visíveis após o login no aplicativo.
"""

import os
import re
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from urllib.parse import urlparse

import boto3

_PADRAO_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_PADRAO_CODIGO_PEDIDO = re.compile(r"^[A-Za-z0-9_-]{3,40}$")
_PADRAO_USER_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_AVISO_PRIVACIDADE = (
    "Por privacidade, os detalhes do seu pedido só aparecem após entrar na sua conta."
)
URL_APP_PADRAO = "https://continuo.local"


class TipoNotificacao(StrEnum):
    """Tipos alinhados aos eventos e exceções de `compras/servico.py` e `reconciliacao.py`."""

    COMPRA_CONFIRMADA = "COMPRA_CONFIRMADA"
    ENTREGUE = "ENTREGUE"
    APROVACAO = "APROVACAO"
    NOVO_MANDATO = "NOVO_MANDATO"
    DECISAO = "DECISAO"
    ESTOQUE_BAIXO = "ESTOQUE_BAIXO"
    PENDENCIA = "PENDENCIA"


# Sinônimos aceitos para compatibilidade com integrações externas.
_ALIASES: dict[str, TipoNotificacao] = {
    "APROVACAO_NECESSARIA": TipoNotificacao.APROVACAO,
    "SEM_COMPRA": TipoNotificacao.DECISAO,
    "PAGO_SEM_PEDIDO": TipoNotificacao.PENDENCIA,
}


class ErroNotificacao(ValueError):
    """Evento ou configuração inválida para envio da notificação."""


@dataclass(frozen=True)
class MensagemEmail:
    assunto: str
    corpo_texto: str
    link: str


@dataclass(frozen=True)
class _ModeloEmail:
    assunto: str
    introducao: str
    acao: str
    rota: str
    inclui_codigo_pedido: bool = False


_MODELOS: dict[TipoNotificacao, _ModeloEmail] = {
    TipoNotificacao.COMPRA_CONFIRMADA: _ModeloEmail(
        assunto="Contínuo: sua reposição foi confirmada",
        introducao="Sua reposição automática foi concluída dentro dos limites que você autorizou.",
        acao="Entre no aplicativo para ver o comprovante e a previsão de entrega.",
        rota="/paciente/historico",
        inclui_codigo_pedido=True,
    ),
    TipoNotificacao.ENTREGUE: _ModeloEmail(
        assunto="Contínuo: sua entrega foi confirmada",
        introducao="A entrega da sua reposição foi confirmada e o seu estoque estimado foi atualizado.",
        acao="Entre no aplicativo para conferir os detalhes.",
        rota="/paciente/historico",
        inclui_codigo_pedido=True,
    ),
    TipoNotificacao.APROVACAO: _ModeloEmail(
        assunto="Contínuo: há uma decisão aguardando sua confirmação",
        introducao="Encontramos uma opção fora do limite por compra que você autorizou. Nenhum valor foi cobrado.",
        acao="Entre no aplicativo para revisar os detalhes e decidir se deseja aprovar com seu código de segurança.",
        rota="/paciente/decisao",
    ),
    TipoNotificacao.NOVO_MANDATO: _ModeloEmail(
        assunto="Contínuo: sua autorização chegou ao limite",
        introducao="O limite total ou o número de compras da sua autorização atual foi atingido. Nenhuma nova compra será feita.",
        acao="Entre no aplicativo se quiser criar uma nova autorização.",
        rota="/paciente/autorizacao/nova",
    ),
    TipoNotificacao.DECISAO: _ModeloEmail(
        assunto="Contínuo: não foi possível concluir a reposição",
        introducao="Neste ciclo, nenhuma compra foi concluída e nenhum valor foi cobrado.",
        acao="Entre no aplicativo para conferir a situação e os próximos passos.",
        rota="/paciente",
    ),
    TipoNotificacao.ESTOQUE_BAIXO: _ModeloEmail(
        assunto="Contínuo: hora de conferir sua reposição",
        introducao="Sua próxima reposição merece atenção para evitar ficar sem o seu acompanhamento.",
        acao="Entre no aplicativo para conferir a situação atual.",
        rota="/paciente",
    ),
    TipoNotificacao.PENDENCIA: _ModeloEmail(
        assunto="Contínuo: sua reposição precisa de atenção",
        introducao="Identificamos uma pendência no andamento do seu pedido. Não é necessário fazer um novo pagamento.",
        acao="Entre no aplicativo para acompanhar o atendimento.",
        rota="/paciente/historico",
        inclui_codigo_pedido=True,
    ),
}


def _validar_email(endereco: Any) -> str:
    if not isinstance(endereco, str):
        raise ErroNotificacao("Endereço de e-mail ausente.")
    limpo = endereco.strip()
    if "\r" in limpo or "\n" in limpo or not _PADRAO_EMAIL.match(limpo):
        raise ErroNotificacao("Endereço de e-mail inválido.")
    return limpo


def _validar_url_app(url: Any) -> str:
    if not isinstance(url, str):
        raise ErroNotificacao("URL do aplicativo ausente.")
    limpa = url.strip().rstrip("/")
    parsed = urlparse(limpa)
    if parsed.scheme not in {"https", "http"} or not parsed.netloc or "\r" in limpa or "\n" in limpa:
        raise ErroNotificacao("URL do aplicativo inválida.")
    return limpa


def _validar_codigo_pedido(codigo: Any) -> str | None:
    """Aceita apenas códigos opacos curtos (ex.: PED-A1B2C3D4) para impedir texto clínico."""
    if not isinstance(codigo, str):
        return None
    limpo = codigo.strip()
    if not _PADRAO_CODIGO_PEDIDO.match(limpo):
        return None
    return limpo


def _converter_tipo(tipo: TipoNotificacao | str | None) -> TipoNotificacao:
    if isinstance(tipo, TipoNotificacao):
        return tipo
    if not isinstance(tipo, str):
        raise ErroNotificacao("Tipo de notificação ausente.")
    chave = tipo.strip()
    if chave in _ALIASES:
        return _ALIASES[chave]
    try:
        return TipoNotificacao(chave)
    except ValueError as exc:
        raise ErroNotificacao(f"Tipo de notificação desconhecido: {tipo}") from exc


def buscar_email_por_user_id(cognito: Any, user_pool_id: str, user_id: Any) -> str:
    """Resolve `userId` (claim `sub` do Cognito) para o e-mail cadastrado."""
    if not isinstance(user_id, str) or not _PADRAO_USER_ID.match(user_id.strip()):
        raise ErroNotificacao("userId inválido.")
    sub = user_id.strip()
    resposta = cognito.list_users(
        UserPoolId=user_pool_id,
        Filter=f'sub = "{sub}"',
        Limit=1,
    )
    usuarios = resposta.get("Users") or []
    if not usuarios:
        raise ErroNotificacao("Usuário não encontrado no Cognito.")
    atributos = {attr["Name"]: attr["Value"] for attr in usuarios[0].get("Attributes") or []}
    return _validar_email(atributos.get("email"))


def montar_email(
    tipo: TipoNotificacao | str,
    url_app: str,
    codigo_pedido: str | None = None,
) -> MensagemEmail:
    """Monta assunto e corpo em português simples, sem nenhum dado de saúde."""
    tipo_enum = _converter_tipo(tipo)
    base_url = _validar_url_app(url_app)
    modelo = _MODELOS[tipo_enum]
    link = f"{base_url}{modelo.rota}"

    linhas = [
        "Olá,",
        "",
        modelo.introducao,
    ]

    codigo_valido = _validar_codigo_pedido(codigo_pedido) if modelo.inclui_codigo_pedido else None
    if codigo_valido is not None:
        linhas.extend(["", f"Código do pedido: {codigo_valido}"])

    linhas.extend(
        [
            "",
            modelo.acao,
            link,
            "",
            _AVISO_PRIVACIDADE,
            "",
            "Equipe Contínuo",
        ]
    )

    return MensagemEmail(
        assunto=modelo.assunto,
        corpo_texto="\n".join(linhas),
        link=link,
    )


class Notificador:
    """Envia avisos por e-mail via SES ignorando qualquer campo clínico do evento."""

    def __init__(
        self,
        ses: Any,
        remetente: str,
        url_app: str,
        cognito: Any = None,
        user_pool_id: str | None = None,
    ):
        self._ses = ses
        self._remetente = _validar_email(remetente)
        self._url_app = _validar_url_app(url_app)
        self._cognito = cognito
        self._user_pool_id = user_pool_id.strip() if isinstance(user_pool_id, str) and user_pool_id.strip() else None

    def _resolver_destinatario(self, evento: dict[str, Any]) -> str:
        if "destinatario" in evento and evento["destinatario"] is not None:
            return _validar_email(evento["destinatario"])
        if "userId" in evento and evento["userId"] is not None:
            if self._cognito is None or self._user_pool_id is None:
                raise ErroNotificacao("USER_POOL_ID não configurado para resolver userId.")
            return buscar_email_por_user_id(self._cognito, self._user_pool_id, evento["userId"])
        raise ErroNotificacao("Informe destinatario ou userId.")

    def notificar(self, evento: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(evento, dict):
            raise ErroNotificacao("Evento inválido.")

        tipo = _converter_tipo(evento.get("tipo"))
        destinatario = self._resolver_destinatario(evento)
        codigo_pedido = evento.get("codigoPedido") or evento.get("codigo")

        # Campos como titulo, medicamento, principioAtivo, dosagem, sku, laboratorio,
        # motivo, justificativa, valorCentavos e mensagem são propositalmente ignorados.
        mensagem = montar_email(
            tipo=tipo,
            url_app=self._url_app,
            codigo_pedido=codigo_pedido,
        )

        resposta = self._ses.send_email(
            Source=self._remetente,
            Destination={"ToAddresses": [destinatario]},
            Message={
                "Subject": {"Data": mensagem.assunto, "Charset": "UTF-8"},
                "Body": {"Text": {"Data": mensagem.corpo_texto, "Charset": "UTF-8"}},
            },
        )
        return {
            "enviada": True,
            "tipo": tipo.value,
            "messageId": resposta.get("MessageId", ""),
        }


def handler(evento: dict[str, Any], contexto: Any) -> dict[str, Any]:
    """Entrada Lambda invocada de forma assíncrona pelo backend."""
    remetente = os.environ.get("REMETENTE_SES", "")
    url_app = os.environ.get("URL_APP", URL_APP_PADRAO)
    user_pool_id = os.environ.get("USER_POOL_ID")
    cognito = boto3.client("cognito-idp") if user_pool_id else None
    notificador = Notificador(
        boto3.client("ses"),
        remetente=remetente,
        url_app=url_app,
        cognito=cognito,
        user_pool_id=user_pool_id,
    )
    return notificador.notificar(evento)
