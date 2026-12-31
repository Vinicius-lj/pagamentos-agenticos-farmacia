"""Prova que o login e a proteção da API funcionam na AWS, sem depender do site.

    python scripts/testar_login.py --email paciente@continuo.demo

No Git Bash, use `winpty python`, para a senha não aparecer nem travar o terminal.
"""

import argparse

from saidas import ler_saidas
from sessao import chamar, entrar, pedir_senha

parser = argparse.ArgumentParser()
parser.add_argument("--email", required=True)
email = parser.parse_args().email

saidas = ler_saidas()
print("Sem login:", *chamar(saidas, "GET", "/eu"))
print("Com login:", *chamar(saidas, "GET", "/eu", entrar(saidas, email, pedir_senha())))
