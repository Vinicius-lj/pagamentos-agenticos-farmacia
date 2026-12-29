"""Monta o pacote do agente para o AgentCore Runtime, sem precisar de Docker.

O AgentCore roda em Linux ARM64, então as bibliotecas são baixadas para essa
plataforma. Rodar antes do `cdk deploy`.
"""

import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).parents[1]
DESTINO = RAIZ / "infra" / ".pacotes" / "agente"

REQUISITOS = str(RAIZ / "backend" / "requirements-agente.txt")
COMUNS = ["--target", str(DESTINO), "--python-version", "3.12", "--only-binary", ":all:"]

if uv := shutil.which("uv"):
    comando = [uv, "pip", "install", "-r", REQUISITOS, *COMUNS, "--python-platform", "aarch64-manylinux_2_28"]
else:
    comando = [sys.executable, "-m", "pip", "install", "-r", REQUISITOS, *COMUNS, "--no-compile"]
    comando += ["--platform", "manylinux_2_28_aarch64", "--platform", "manylinux2014_aarch64"]

shutil.rmtree(DESTINO, ignore_errors=True)
# Argumentos extras vão para o instalador, como --native-tls no uv.
subprocess.run(comando + sys.argv[1:], check=True)
shutil.copytree(
    RAIZ / "backend" / "src" / "continuo",
    DESTINO / "continuo",
    ignore=shutil.ignore_patterns("__pycache__"),
)
(DESTINO / "main.py").write_text(
    'from continuo.agente.principal import app\n\nif __name__ == "__main__":\n    app.run()\n',
    encoding="utf-8",
)
print(f"Pacote pronto em {DESTINO}")
