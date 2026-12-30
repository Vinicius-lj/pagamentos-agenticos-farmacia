"""Prova que o login e a proteção da API funcionam na AWS, sem depender do site.

    python scripts/testar_login.py --email paciente@continuo.demo

No Git Bash, use `winpty python`, para a senha não aparecer nem travar o terminal.
"""

import argparse
import getpass
import json
import urllib.error
import urllib.request
from pathlib import Path

import boto3
from botocore import UNSIGNED
from botocore.config import Config

SAIDAS = Path(__file__).parents[1] / "infra" / "cdk.out" / "saidas.json"

parser = argparse.ArgumentParser()
parser.add_argument("--email", required=True)
opcoes = parser.parse_args()

saidas = json.loads(SAIDAS.read_text(encoding="utf-8"))["Continuo"]
cliente = next(valor for chave, valor in saidas.items() if chave.startswith("LoginSiteClienteId"))


def consultar(token: str | None) -> tuple[int, str]:
    pedido = urllib.request.Request(f"{saidas['ApiUrl']}/eu")
    if token:
        pedido.add_header("authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(pedido, timeout=15) as resposta:
            return resposta.status, resposta.read().decode()
    except urllib.error.HTTPError as erro:
        return erro.code, erro.read().decode()


print("Sem login:", *consultar(None))

# O login usa só dados públicos, como no navegador. Não precisa de credencial da AWS.
cognito = boto3.client("cognito-idp", region_name="us-east-1", config=Config(signature_version=UNSIGNED))
try:
    inicio = cognito.initiate_auth(
        ClientId=cliente,
        AuthFlow="USER_PASSWORD_AUTH",
        AuthParameters={"USERNAME": opcoes.email, "PASSWORD": getpass.getpass("Senha: ").strip()},
    )
    fim = cognito.respond_to_auth_challenge(
        ClientId=cliente,
        ChallengeName="SOFTWARE_TOKEN_MFA",
        Session=inicio["Session"],
        ChallengeResponses={
            "USERNAME": inicio["ChallengeParameters"].get("USER_ID_FOR_SRP", opcoes.email),
            "SOFTWARE_TOKEN_MFA_CODE": input("Código do aplicativo: ").strip(),
        },
    )
except cognito.exceptions.NotAuthorizedException:
    raise SystemExit("E-mail ou senha incorretos.")
except (cognito.exceptions.CodeMismatchException, cognito.exceptions.ExpiredCodeException):
    raise SystemExit("Código incorreto ou já usado. Espere o próximo.")

print("Com login:", *consultar(fim["AuthenticationResult"]["AccessToken"]))
