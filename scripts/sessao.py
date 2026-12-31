"""Login de teste e chamadas à API publicada, com os mesmos passos do site."""

import getpass
import json
import urllib.error
import urllib.request

import boto3
from botocore import UNSIGNED
from botocore.config import Config
from saidas import REGIAO, saida


def entrar(saidas: dict, email: str, senha: str) -> str:
    """Pede o código do aplicativo e devolve o token de acesso."""
    cliente = saida(saidas, "LoginSiteClienteId")
    # O login usa só dados públicos, como no navegador.
    cognito = boto3.client("cognito-idp", region_name=REGIAO, config=Config(signature_version=UNSIGNED))
    try:
        inicio = cognito.initiate_auth(
            ClientId=cliente,
            AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": email, "PASSWORD": senha},
        )
        fim = cognito.respond_to_auth_challenge(
            ClientId=cliente,
            ChallengeName="SOFTWARE_TOKEN_MFA",
            Session=inicio["Session"],
            ChallengeResponses={
                "USERNAME": inicio["ChallengeParameters"].get("USER_ID_FOR_SRP", email),
                "SOFTWARE_TOKEN_MFA_CODE": input("Código do aplicativo: ").strip(),
            },
        )
    except cognito.exceptions.NotAuthorizedException:
        raise SystemExit("E-mail ou senha incorretos.")
    except (cognito.exceptions.CodeMismatchException, cognito.exceptions.ExpiredCodeException):
        raise SystemExit("Código incorreto ou já usado. Rode de novo com o próximo.")
    return fim["AuthenticationResult"]["AccessToken"]


def pedir_senha() -> str:
    return getpass.getpass("Senha: ").strip()


def chamar(saidas: dict, metodo: str, caminho: str, token: str | None = None, corpo: dict | None = None):
    """(status, resposta) da API, sem levantar erro para 4xx."""
    pedido = urllib.request.Request(
        saida(saidas, "ApiUrl") + caminho,
        method=metodo,
        data=json.dumps(corpo).encode() if corpo is not None else None,
        headers={"content-type": "application/json"} | ({"authorization": f"Bearer {token}"} if token else {}),
    )
    try:
        with urllib.request.urlopen(pedido, timeout=35) as resposta:
            return resposta.status, json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        return erro.code, json.loads(erro.read() or b"{}")
