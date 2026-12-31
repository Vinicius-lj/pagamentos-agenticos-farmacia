"""Mostra o histórico das autorizações reais: o que o agente decidiu, pagou e entregou.

    python scripts/ver_tarefas.py
"""

import boto3
from boto3.dynamodb.conditions import Key
from saidas import REGIAO, ler_saidas, saida

EXPLORADOR = "https://sepolia.basescan.org/tx/"


def mostrar(tabelas: dict, avisar=print) -> None:
    mandatos = [
        m
        for m in tabelas["Mandatos"].scan()["Items"]
        # Fora os dos cenários de teste e os que não chegaram a ser assinados.
        if not m["mandateId"].startswith("teste-") and m["situacao"] != "RASCUNHO"
    ]
    if not mandatos:
        avisar("Nenhuma autorização assinada ainda.")
    excecoes = tabelas["Excecoes"].scan()["Items"]
    for m in sorted(mandatos, key=lambda m: m.get("assinadoEm", "")):
        mandate_id = m["mandateId"]
        avisar(f"\nMandato {mandate_id}: {m['situacao']}")
        avisar(f"  Próxima busca: {m.get('proximaConsultaEm') or 'não agendada'}")
        for compra in tabelas["Compras"].query(KeyConditionExpression=Key("mandateId").eq(mandate_id))["Items"]:
            valor = f"R$ {int(compra['valorCentavos']) / 100:.2f}".replace(".", ",")
            avisar(f"  Compra {compra['ciclo']}: {compra['situacao']}, {compra['farmacia']}, {valor}")
            avisar(f"    Justificativa: {compra['justificativa']}")
            if compra.get("transacao"):
                avisar(f"    Transação: {EXPLORADOR}{compra['transacao']}")
        for e in (e for e in excecoes if e["mandateId"] == mandate_id):
            avisar(f"  Decisão do paciente ({e['tipo']}): {e['situacao']}. {e.get('motivo', '')}")
        for numero in range(1, int(m.get("cicloAtual", 0)) + 1):
            tarefa = f"{mandate_id}#{numero:03d}"
            eventos = tabelas["Eventos"].query(KeyConditionExpression=Key("taskId").eq(tarefa))["Items"]
            for evento in eventos:
                avisar(f"  {evento['ordem'][:19]}  {evento['tipo']}  {evento.get('dados') or ''}")


if __name__ == "__main__":
    saidas, banco = ler_saidas(), boto3.resource("dynamodb", region_name=REGIAO)
    mostrar({n: banco.Table(saida(saidas, f"DadosTabela{n}")) for n in ("Mandatos", "Compras", "Excecoes", "Eventos")})
