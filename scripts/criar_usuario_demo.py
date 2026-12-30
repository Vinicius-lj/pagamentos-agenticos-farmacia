"""Cria um usuário de demonstração já com o segundo fator configurado.

    python scripts/criar_usuario_demo.py --email paciente@continuo.demo --nome Maria --grupo paciente

O e-mail pode ser fictício: nada é enviado. A senha e a chave do autenticador
aparecem uma única vez, só neste terminal. Não colar em chats nem no repositório.
Repetir o comando para o mesmo e-mail troca a senha.
"""

import argparse
import json
import secrets
from pathlib import Path

import boto3

SAIDAS = Path(__file__).parents[1] / "infra" / "cdk.out" / "saidas.json"

parser = argparse.ArgumentParser()
parser.add_argument("--email", required=True)
parser.add_argument("--nome", required=True)
parser.add_argument("--grupo", required=True, choices=["paciente", "operadora"])
opcoes = parser.parse_args()


def saida(nome: str) -> str:
    """Valor gravado por `cdk deploy --outputs-file cdk.out/saidas.json`."""
    valores = json.loads(SAIDAS.read_text(encoding="utf-8"))["Continuo"]
    return next(valor for chave, valor in valores.items() if chave.startswith(nome))


cognito = boto3.client("cognito-idp", region_name="us-east-1")
usuarios, cliente = saida("LoginUsuariosId"), saida("LoginSiteClienteId")
senha = f"Aa1!{secrets.token_urlsafe(15)}"

try:
    cognito.admin_create_user(
        UserPoolId=usuarios,
        Username=opcoes.email,
        MessageAction="SUPPRESS",
        UserAttributes=[
            {"Name": "email", "Value": opcoes.email},
            {"Name": "email_verified", "Value": "true"},
            {"Name": "name", "Value": opcoes.nome},
        ],
    )
except cognito.exceptions.UsernameExistsException:
    print("Esse usuário já existe: vou gerar uma senha nova.")
cognito.admin_set_user_password(
    UserPoolId=usuarios, Username=opcoes.email, Password=senha, Permanent=True
)
cognito.admin_add_user_to_group(UserPoolId=usuarios, Username=opcoes.email, GroupName=opcoes.grupo)

# O primeiro login exige configurar o autenticador antes de liberar o acesso.
login = cognito.initiate_auth(
    ClientId=cliente,
    AuthFlow="USER_PASSWORD_AUTH",
    AuthParameters={"USERNAME": opcoes.email, "PASSWORD": senha},
)
print(f"\nE-mail: {opcoes.email}\nSenha:  {senha}")
if login["ChallengeName"] != "MFA_SETUP":
    raise SystemExit("O autenticador já estava configurado e continua o mesmo.")

chave = cognito.associate_software_token(Session=login["Session"])
print(f"\nNo aplicativo autenticador, escolha inserir chave manualmente:\n{chave['SecretCode']}\n")

sessao = chave["Session"]
while True:
    codigo = input("Código de 6 dígitos que apareceu no aplicativo: ").strip()
    try:
        cognito.verify_software_token(Session=sessao, UserCode=codigo)
        break
    except (
        cognito.exceptions.EnableSoftwareTokenMFAException,
        cognito.exceptions.CodeMismatchException,
        cognito.exceptions.InvalidParameterException,
    ):
        print("Código não aceito. Espere o próximo e tente de novo.")

cognito.admin_set_user_mfa_preference(
    UserPoolId=usuarios,
    Username=opcoes.email,
    SoftwareTokenMfaSettings={"Enabled": True, "PreferredMfa": True},
)
print("Pronto. O usuário já pode entrar com senha e código.")
