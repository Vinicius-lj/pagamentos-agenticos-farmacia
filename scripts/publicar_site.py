"""Gera o site com os endereços da AWS e publica no Amplify.

    python scripts/publicar_site.py

Precisa do Node.js e do `npm ci` já executado em `frontend/`.
"""

import io
import os
import shutil
import subprocess
import time
import urllib.request
import zipfile
from pathlib import Path

import boto3
from saidas import REGIAO, ler_saidas, saida

FRONTEND = Path(__file__).parents[1] / "frontend"
RAMO = "main"


def compactar(pasta: Path) -> bytes:
    """O Amplify espera o index.html na raiz do arquivo, e não dentro de `dist`."""
    memoria = io.BytesIO()
    with zipfile.ZipFile(memoria, "w", zipfile.ZIP_DEFLATED) as arquivo:
        for caminho in sorted(p for p in pasta.rglob("*") if p.is_file()):
            arquivo.write(caminho, caminho.relative_to(pasta).as_posix())
    return memoria.getvalue()


def principal() -> None:
    saidas = ler_saidas()
    npm = shutil.which("npm")
    if not npm:
        raise SystemExit("Node.js não encontrado.")
    # Estes valores são públicos e valem mais que os de `.env.local`.
    ambiente = {
        "VITE_DATA_MODE": "api",
        "VITE_API_URL": saida(saidas, "ApiUrl"),
        "VITE_COGNITO_CLIENT_ID": saida(saidas, "LoginSiteClienteId"),
    }
    subprocess.run([npm, "run", "build"], cwd=FRONTEND, env=os.environ | ambiente, check=True)

    amplify = boto3.client("amplify", region_name=REGIAO)
    destino = {"appId": saida(saidas, "SiteAppId"), "branchName": RAMO}
    envio = amplify.create_deployment(**destino)
    pedido = urllib.request.Request(
        envio["zipUploadUrl"],
        data=compactar(FRONTEND / "dist"),
        method="PUT",
        headers={"content-type": "application/zip"},
    )
    urllib.request.urlopen(pedido, timeout=60).close()
    amplify.start_deployment(**destino, jobId=envio["jobId"])

    for _ in range(60):
        situacao = amplify.get_job(**destino, jobId=envio["jobId"])["job"]["summary"]["status"]
        if situacao in ("SUCCEED", "FAILED", "CANCELLED"):
            break
        time.sleep(3)
    if situacao != "SUCCEED":
        raise SystemExit(f"A publicação terminou como {situacao}. Veja o console do Amplify.")
    print(f"\nSite no ar: {saida(saidas, 'SiteUrl')}")


if __name__ == "__main__":
    principal()
