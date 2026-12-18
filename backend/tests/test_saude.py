import json

from continuo.saude import handler


def test_saude_responde_ok():
    resposta = handler({}, None)

    assert resposta["statusCode"] == 200
    assert json.loads(resposta["body"]) == {"status": "ok"}
