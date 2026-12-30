import json
from datetime import UTC, datetime, timedelta

import pytest

from continuo.identidade import handler, usuario_do

AGORA = datetime(2027, 1, 4, 12, 0, 0, 500_000, tzinfo=UTC)


def evento(entrou_em=AGORA, grupos="[paciente]", **extra):
    dados = {"sub": "usr_001", "auth_time": str(int(entrou_em.timestamp())), "cognito:groups": grupos}
    return {"requestContext": {"authorizer": {"jwt": {"claims": dados}}}, **extra}


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [("[paciente]", {"paciente"}), ("[paciente operadora]", {"paciente", "operadora"}), ("", set())],
)
def test_le_os_grupos_do_token(texto, esperado):
    assert usuario_do(evento(grupos=texto)).grupos == esperado


def test_ignora_usuario_informado_no_corpo():
    resposta = handler(evento(body=json.dumps({"userId": "outra_pessoa"})), None)

    assert json.loads(resposta["body"]) == {"userId": "usr_001", "grupos": ["paciente"]}


def test_confirmacao_feita_depois_do_pedido_vale():
    usuario = usuario_do(evento(entrou_em=AGORA))

    assert usuario.confirmou_depois_de(AGORA, AGORA + timedelta(minutes=1))


def test_login_antigo_nao_vale_como_confirmacao():
    usuario = usuario_do(evento(entrou_em=AGORA - timedelta(minutes=2)))

    assert not usuario.confirmou_depois_de(AGORA, AGORA)


def test_confirmacao_vence():
    usuario = usuario_do(evento(entrou_em=AGORA))

    assert not usuario.confirmou_depois_de(AGORA, AGORA + timedelta(minutes=6))
