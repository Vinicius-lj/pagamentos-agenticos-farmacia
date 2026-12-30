"""Testes das notificações por e-mail via SES e proteção contra vazamento de dados clínicos."""

import os
from unittest.mock import patch

import pytest

from continuo.notificacoes import (
    ErroNotificacao,
    Notificador,
    TipoNotificacao,
    handler,
    montar_email,
)

REMETENTE = "avisos@continuo.example"
DESTINATARIO = "paciente@example.com"
USER_ID = "usr_001-abc"
USER_POOL_ID = "us-east-1_DemoPool"
URL_APP = "https://main.demo.amplifyapp.com"


class SesFalso:
    def __init__(self, erro: Exception | None = None):
        self.chamadas: list[dict] = []
        self._erro = erro

    def send_email(self, **kwargs):
        if self._erro is not None:
            raise self._erro
        self.chamadas.append(kwargs)
        return {"MessageId": f"msg-{len(self.chamadas)}"}


class CognitoFalso:
    def __init__(self, usuarios: dict[str, str]):
        self._usuarios = usuarios
        self.chamadas: list[dict] = []

    def list_users(self, **kwargs):
        self.chamadas.append(kwargs)
        filtro = kwargs.get("Filter", "")
        for sub, email in self._usuarios.items():
            if filtro == f'sub = "{sub}"':
                return {"Users": [{"Attributes": [{"Name": "email", "Value": email}]}]}
        return {"Users": []}


@pytest.mark.parametrize(
    ("tipo", "rota_esperada"),
    [
        (TipoNotificacao.COMPRA_CONFIRMADA, "/paciente/historico"),
        (TipoNotificacao.ENTREGUE, "/paciente/historico"),
        (TipoNotificacao.APROVACAO, "/paciente/decisao"),
        (TipoNotificacao.NOVO_MANDATO, "/paciente/autorizacao/nova"),
        (TipoNotificacao.DECISAO, "/paciente"),
        (TipoNotificacao.ESTOQUE_BAIXO, "/paciente"),
        (TipoNotificacao.PENDENCIA, "/paciente/historico"),
    ],
)
def test_envia_todos_os_tipos_com_assunto_corpo_e_link_corretos(tipo, rota_esperada):
    ses = SesFalso()
    notificador = Notificador(ses, remetente=REMETENTE, url_app=f"{URL_APP}/")

    resultado = notificador.notificar(
        {"tipo": tipo.value, "destinatario": DESTINATARIO, "codigo": "PED-A1B2C3D4"}
    )

    assert resultado == {"enviada": True, "tipo": tipo.value, "messageId": "msg-1"}
    assert len(ses.chamadas) == 1
    envio = ses.chamadas[0]
    assert envio["Source"] == REMETENTE
    assert envio["Destination"] == {"ToAddresses": [DESTINATARIO]}
    assert envio["Message"]["Subject"]["Charset"] == "UTF-8"
    assert envio["Message"]["Body"]["Text"]["Charset"] == "UTF-8"

    assunto = envio["Message"]["Subject"]["Data"]
    corpo = envio["Message"]["Body"]["Text"]["Data"]
    assert assunto.startswith("Contínuo:")
    assert f"{URL_APP}{rota_esperada}" in corpo
    assert "só aparecem após entrar na sua conta" in corpo


@pytest.mark.parametrize(
    ("alias", "tipo_canonico"),
    [
        ("APROVACAO_NECESSARIA", "APROVACAO"),
        ("SEM_COMPRA", "DECISAO"),
        ("PAGO_SEM_PEDIDO", "PENDENCIA"),
    ],
)
def test_aceita_aliases_de_eventos_e_excecoes_do_backend(alias, tipo_canonico):
    ses = SesFalso()
    notificador = Notificador(ses, remetente=REMETENTE, url_app=URL_APP)

    resultado = notificador.notificar({"tipo": alias, "destinatario": DESTINATARIO})

    assert resultado == {"enviada": True, "tipo": tipo_canonico, "messageId": "msg-1"}


@pytest.mark.parametrize("tipo", list(TipoNotificacao))
def test_email_nunca_cita_remedio_nem_valor_mesmo_com_payload_real(tipo):
    ses = SesFalso()
    notificador = Notificador(ses, remetente=REMETENTE, url_app=URL_APP)
    termos_proibidos = [
        "Losartana 50 mg",
        "losartana",
        "potassica",
        "50 mg",
        "losartana-50mg-30cp-lab-a",
        "Laboratório A",
        "pressão alta",
        "hipertensão",
        "prefiro genérico",
        "5200",
    ]

    resultado = notificador.notificar(
        {
            "tipo": tipo.value,
            "destinatario": DESTINATARIO,
            "userId": USER_ID,
            "mandateId": "7f0c6c1e-5b0e-4d53",
            "ciclo": "2027-06",
            "valorCentavos": 5200,
            "titulo": "Losartana 50 mg",
            "medicamento": "Losartana 50 mg",
            "principioAtivo": "losartana potassica",
            "dosagem": "50 mg",
            "dosagemMg": 50,
            "sku": "losartana-50mg-30cp-lab-a",
            "laboratorio": "Laboratório A",
            "motivo": "Tratamento de hipertensão",
            "justificativa": "Paciente usa para pressão alta",
            "mensagem": "prefiro genérico",
            "codigoPedido": "Losartana 50 mg",
            "codigo": "Losartana 50 mg",
        }
    )

    envio = ses.chamadas[0]
    texto_completo = (
        envio["Message"]["Subject"]["Data"]
        + "\n"
        + envio["Message"]["Body"]["Text"]["Data"]
        + "\n"
        + str(resultado)
    ).lower()
    for termo in termos_proibidos:
        assert termo.lower() not in texto_completo, f"Termo clínico vazou ({tipo}): {termo}"


def test_codigo_pedido_e_codigo_aceitos_somente_nos_tipos_corretos():
    confirmada = montar_email(TipoNotificacao.COMPRA_CONFIRMADA, URL_APP, "PED-A1B2C3D4")
    entregue = montar_email(TipoNotificacao.ENTREGUE, URL_APP, "CT-0521-038")
    pendencia = montar_email(TipoNotificacao.PENDENCIA, URL_APP, "PED-9999AAAA")
    aprovacao = montar_email(TipoNotificacao.APROVACAO, URL_APP, "PED-A1B2C3D4")
    estoque = montar_email(TipoNotificacao.ESTOQUE_BAIXO, URL_APP, "PED-A1B2C3D4")
    invalido = montar_email(TipoNotificacao.COMPRA_CONFIRMADA, URL_APP, "Losartana 50 mg")

    assert "PED-A1B2C3D4" in confirmada.corpo_texto
    assert "CT-0521-038" in entregue.corpo_texto
    assert "PED-9999AAAA" in pendencia.corpo_texto
    assert "PED-A1B2C3D4" not in aprovacao.corpo_texto
    assert "PED-A1B2C3D4" not in estoque.corpo_texto
    assert "Código do pedido" not in invalido.corpo_texto
    assert "Losartana" not in invalido.corpo_texto


def test_resolve_user_id_pelo_cognito():
    ses = SesFalso()
    cognito = CognitoFalso({USER_ID: DESTINATARIO})
    notificador = Notificador(
        ses,
        remetente=REMETENTE,
        url_app=URL_APP,
        cognito=cognito,
        user_pool_id=USER_POOL_ID,
    )

    resultado = notificador.notificar(
        {"tipo": "COMPRA_CONFIRMADA", "userId": USER_ID, "codigo": "PED-A1B2C3D4"}
    )

    assert resultado == {"enviada": True, "tipo": "COMPRA_CONFIRMADA", "messageId": "msg-1"}
    assert cognito.chamadas == [
        {"UserPoolId": USER_POOL_ID, "Filter": f'sub = "{USER_ID}"', "Limit": 1}
    ]
    assert ses.chamadas[0]["Destination"] == {"ToAddresses": [DESTINATARIO]}
    assert "PED-A1B2C3D4" in ses.chamadas[0]["Message"]["Body"]["Text"]["Data"]


def test_user_id_invalido_desconhecido_ou_sem_user_pool_e_recusado():
    ses = SesFalso()
    cognito = CognitoFalso({USER_ID: DESTINATARIO})
    notificador = Notificador(
        ses,
        remetente=REMETENTE,
        url_app=URL_APP,
        cognito=cognito,
        user_pool_id=USER_POOL_ID,
    )

    # Tentativa de injeção no filtro do Cognito é bloqueada antes de chamar list_users.
    with pytest.raises(ErroNotificacao):
        notificador.notificar({"tipo": "ESTOQUE_BAIXO", "userId": 'usr" OR sub != "'})
    assert cognito.chamadas == []

    # Usuário inexistente.
    with pytest.raises(ErroNotificacao):
        notificador.notificar({"tipo": "ESTOQUE_BAIXO", "userId": "nao-existe"})

    # Sem USER_POOL_ID configurado.
    sem_pool = Notificador(ses, remetente=REMETENTE, url_app=URL_APP)
    with pytest.raises(ErroNotificacao):
        sem_pool.notificar({"tipo": "ESTOQUE_BAIXO", "userId": USER_ID})

    # Sem destinatario e sem userId.
    with pytest.raises(ErroNotificacao):
        sem_pool.notificar({"tipo": "ESTOQUE_BAIXO"})

    assert ses.chamadas == []


@pytest.mark.parametrize(
    "destinatario",
    ["", "   ", "sem-arroba", "a@b", "user@example.com\r\nBcc: evil@example.com"],
)
def test_destinatario_invalido_ou_com_quebra_de_linha_e_recusado(destinatario):
    ses = SesFalso()
    notificador = Notificador(ses, remetente=REMETENTE, url_app=URL_APP)

    with pytest.raises(ErroNotificacao):
        notificador.notificar({"tipo": "DECISAO", "destinatario": destinatario})

    assert ses.chamadas == []


def test_tipo_desconhecido_e_recusado():
    ses = SesFalso()
    notificador = Notificador(ses, remetente=REMETENTE, url_app=URL_APP)

    with pytest.raises(ErroNotificacao):
        notificador.notificar({"tipo": "INEXISTENTE", "destinatario": DESTINATARIO})

    assert ses.chamadas == []


@pytest.mark.parametrize("url_invalida", ["", "javascript:alert(1)", "ftp://example.com", "sem-esquema"])
def test_url_app_invalida_e_recusada(url_invalida):
    with pytest.raises(ErroNotificacao):
        montar_email(TipoNotificacao.DECISAO, url_invalida)


def test_handler_usa_variaveis_de_ambiente_e_cognito_quando_configurado():
    ses = SesFalso()
    cognito = CognitoFalso({USER_ID: DESTINATARIO})

    def cliente_falso(nome):
        return ses if nome == "ses" else cognito

    with (
        patch.dict(
            os.environ,
            {"REMETENTE_SES": REMETENTE, "URL_APP": URL_APP, "USER_POOL_ID": USER_POOL_ID},
            clear=True,
        ),
        patch("continuo.notificacoes.boto3.client", side_effect=cliente_falso) as mock_client,
    ):
        resposta = handler({"tipo": "ESTOQUE_BAIXO", "userId": USER_ID}, None)

    assert mock_client.call_count == 2
    assert resposta == {"enviada": True, "tipo": "ESTOQUE_BAIXO", "messageId": "msg-1"}
    assert ses.chamadas[0]["Source"] == REMETENTE
    assert ses.chamadas[0]["Destination"] == {"ToAddresses": [DESTINATARIO]}
    assert f"{URL_APP}/paciente" in ses.chamadas[0]["Message"]["Body"]["Text"]["Data"]

    with (
        patch.dict(os.environ, {"URL_APP": URL_APP}, clear=True),
        patch("continuo.notificacoes.boto3.client", return_value=ses),
    ):
        with pytest.raises(ErroNotificacao):
            handler({"tipo": "ESTOQUE_BAIXO", "destinatario": DESTINATARIO}, None)


def test_erro_no_ses_nao_e_engolido():
    ses = SesFalso(erro=RuntimeError("SES indisponível"))
    notificador = Notificador(ses, remetente=REMETENTE, url_app=URL_APP)

    with pytest.raises(RuntimeError, match="SES indisponível"):
        notificador.notificar({"tipo": "COMPRA_CONFIRMADA", "destinatario": DESTINATARIO})
