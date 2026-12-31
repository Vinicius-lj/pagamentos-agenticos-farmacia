"""Cria uma autorização de verdade na AWS, com senha e segundo fator, sem depender do site.

    python scripts/testar_mandato.py --email paciente@continuo.demo
    python scripts/testar_mandato.py --email paciente@continuo.demo --revogar

Rodar antes `popular_dados.py`. No Git Bash, use `winpty python`.
"""

import argparse
from datetime import date, timedelta

from saidas import ler_saidas
from sessao import chamar, entrar, pedir_senha


def reais(centavos: int) -> str:
    return f"R$ {centavos / 100:.2f}".replace(".", ",")


def exigir(esperado: int, resposta: tuple[int, dict]) -> dict:
    status, corpo = resposta
    if status != esperado:
        raise SystemExit(f"Resposta {status}: {corpo.get('mensagem') or corpo}")
    return corpo


def principal() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--revogar", action="store_true", help="desliga a autorização atual")
    opcoes = parser.parse_args()

    saidas, senha = ler_saidas(), pedir_senha()
    token = entrar(saidas, opcoes.email, senha)
    if opcoes.revogar:
        atual = exigir(200, chamar(saidas, "GET", "/painel", token))["mandato"]
        if not atual or atual["situacao"] != "ATIVO":
            raise SystemExit("Não há autorização ativa.")
        caminho = f"/mandatos/{atual['mandateId']}/revogacao"
        print("Situação:", exigir(200, chamar(saidas, "POST", caminho, token, {}))["situacao"])
        return

    pedido = {
        "sku": "losartana-50mg-30cp-lab-a",
        "aceitaGenerico": True,
        "farmaciaIds": ["farmacia-alfa", "farmacia-beta"],
        "consumoDiario": 1,
        "comprimidosEmCasa": 12,
        "maxPorCompraCentavos": 4500,
        "maxTotalCentavos": 54000,
        "maxCompras": 12,
        "validoAte": (date.today() + timedelta(days=300)).isoformat(),
        "preferencia": "Prefiro o mesmo laboratório, mas troco se a diferença for grande.",
    }
    rascunho = exigir(201, chamar(saidas, "POST", "/mandatos", token, pedido))
    mostrado = rascunho["pedido"]
    print(
        f"\nRevise a autorização:\n  {mostrado['titulo']}"
        f"\n  Farmácias: {', '.join(f['nome'] for f in mostrado['farmacias'])}"
        f"\n  Até {reais(mostrado['maxPorCompraCentavos'])} por compra"
        f" e {reais(mostrado['maxTotalCentavos'])} no total"
    )
    caminho = f"/mandatos/{rascunho['mandateId']}/assinatura"
    corpo = {"resumo": rascunho["resumo"]}
    status, erro = chamar(saidas, "POST", caminho, token, corpo)
    print(f"\nAssinar sem confirmar de novo: {status} {erro.get('codigo')}")

    print("\nPara assinar, espere aparecer um código NOVO no aplicativo.")
    mandato = exigir(200, chamar(saidas, "POST", caminho, entrar(saidas, opcoes.email, senha), corpo))
    print(f"Assinar depois de confirmar: 200 {mandato['situacao']}")
    print(f"Mandato: {mandato['mandateId']}\nPróxima busca nas farmácias: {mandato['proximaConsultaEm']}")


if __name__ == "__main__":
    principal()
