"""Monta o pacote das Lambdas de compras, com o SDK do AP2, sem precisar de Docker.

As Lambdas rodam em Linux x86_64, então as bibliotecas são baixadas para essa
plataforma. Precisa de Git. Rodar antes do `cdk deploy`.
"""

import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).parents[1]
DESTINO = RAIZ / "infra" / ".pacotes" / "compras"
SDK = next(
    linha
    for linha in (RAIZ / "backend" / "requirements-compras.txt").read_text(encoding="utf-8").splitlines()
    if linha.startswith("ap2 @")
)
# As dependências do SDK, sem o pytest que ele também declara. O boto3 já vem na Lambda.
BIBLIOTECAS = ["cryptography==46.0.5", "jwcrypto==1.5.6", "pydantic==2.12.5", "sd-jwt==0.10.4"]

if uv := shutil.which("uv"):
    instalar = [uv, "pip", "install", "--target", str(DESTINO)]
    plataforma = ["--python-version", "3.12", "--python-platform", "x86_64-manylinux_2_28"]
else:
    instalar = [sys.executable, "-m", "pip", "install", "--target", str(DESTINO), "--no-compile"]
    plataforma = ["--python-version", "3.12"]
    for nome in ("manylinux_2_28_x86_64", "manylinux_2_17_x86_64", "manylinux2014_x86_64"):
        plataforma += ["--platform", nome]

shutil.rmtree(DESTINO, ignore_errors=True)
# Argumentos extras vão para o instalador, como --native-tls no uv.
subprocess.run([*instalar, "--only-binary", ":all:", *plataforma, *BIBLIOTECAS, *sys.argv[1:]], check=True)
# O SDK é Python puro e vem do repositório oficial, por isso é instalado à parte.
subprocess.run([*instalar, "--no-deps", SDK, *sys.argv[1:]], check=True)
shutil.copytree(
    RAIZ / "backend" / "src" / "continuo",
    DESTINO / "continuo",
    ignore=shutil.ignore_patterns("__pycache__"),
)
print(f"Pacote pronto em {DESTINO}")
