"""Roda os cenários da banca na AWS, com pagamento real na testnet, sem o agente nem o site.

    python scripts/testar_compra.py carteira              (só mostra o endereço e o saldo)
    python scripts/testar_compra.py concluida
    python scripts/testar_compra.py bloqueada
    python scripts/testar_compra.py confirmacao-perdida

Rodar antes `popular_dados.py`. Só há ativos de teste.

ATENÇÃO: aqui quem assina a autorização é quem roda o script, com a própria permissão
na AWS. No produto, ela só é assinada depois que o paciente confirma com o segundo fator.
Cada execução cria uma autorização `teste-...`, válida por um dia, e a cancela no fim.
"""

import argparse
import time
import uuid
from datetime import datetime, timedelta, timezone

import boto3
from botocore.config import Config
from popular_dados import FARMACIAS, PRODUTOS
from saidas import REGIAO, ler_saidas, saida, tabelas

from continuo.compras.ap2 import ChaveKms, emitir_mandatos_abertos
from continuo.compras.evm import keccak256, palavra_hex
from continuo.compras.modelos import para_texto
from continuo.compras.pagamento import Carteira, RedeDePagamento
from continuo.contratos import USDC, ComprasViaLambda, Sessao, valor_do_pagamento
from continuo.farmacias.repositorio import Repositorio as RepositorioDaLoja

CENARIOS = ("concluida", "bloqueada", "confirmacao-perdida")
CICLO, USUARIO, SKU = "teste", "usuario-de-teste", "losartana-50mg-30cp-lab-a"
OPCAO = f"farmacia-alfa|{SKU}"
LIMITE = 4500
_EM_ANDAMENTO = ("RESERVADA", "PAGAMENTO_PENDENTE", "PAGAMENTO_INCERTO")


def saldos(carteira, rede) -> dict:
    """Saldos na menor unidade de cada ativo e o mínimo para uma compra."""
    consulta = "0x" + keccak256(b"balanceOf(address)")[:4].hex() + palavra_hex(carteira.endereco)[2:]
    return {
        "usdc": int(rede._rpc("eth_call", {"to": USDC, "data": consulta}, "latest"), 16),
        "eth": int(rede._rpc("eth_getBalance", carteira.endereco, "latest"), 16),
        "usdcMinimo": valor_do_pagamento(LIMITE),
        "ethMinimo": 200_000 * (2 * rede.taxa_base() + 1_000_000),
    }


def criar_autorizacao(tabelas: dict, plataforma, agente, agora: datetime, limite: int) -> str:
    """O papel do Serviço de Mandatos, reduzido ao necessário para o teste."""
    mandate_id = f"teste-{uuid.uuid4()}"
    produto = next(p for p in PRODUTOS if p["sku"] == SKU)
    equivalentes = [p for p in PRODUTOS if p["dosagemMg"] == produto["dosagemMg"] and not p["retencaoReceita"]]
    documentos = emitir_mandatos_abertos(
        {
            "mandateId": mandate_id,
            "userId": USUARIO,
            **{c: produto[c] for c in ("principioAtivo", "dosagemMg", "forma", "quantidade")},
            "aceitaGenerico": True,
            "intervaloMinimoDias": 25,
            "preferencia": "",
        },
        {
            "produtos": [{"sku": p["sku"], "titulo": p["titulo"]} for p in equivalentes],
            "farmacias": [{"id": i, "nome": n} for i, n in FARMACIAS.items()],
            "maxPorCompraCentavos": limite,
            "maxTotalCentavos": 54000,
            "maxCompras": 12,
        },
        plataforma,
        agente,
        # Tolera diferença entre o relógio deste computador e o da AWS.
        agora - timedelta(minutes=5),
        agora + timedelta(days=1),
    )
    tabelas["mandatos"].put_item(Item={"mandateId": mandate_id, "situacao": "ATIVO", **documentos})
    tabelas["estoques"].put_item(
        Item={
            "mandateId": mandate_id,
            "comprimidos": 12,
            "consumoDiario": 1,
            "medidoEm": para_texto(agora),
        }
    )
    return mandate_id


def cancelar(tabelas: dict, mandate_id: str) -> None:
    tabelas["mandatos"].update_item(
        Key={"mandateId": mandate_id},
        UpdateExpression="SET situacao = :r",
        ExpressionAttributeValues={":r": "REVOGADO"},
    )


def executar(cenario: str, mandate_id: str, compras, loja, dormir=time.sleep, avisar=print) -> dict:
    """Devolve {primeira, repetida, final}: a compra, uma segunda tentativa e o desfecho."""
    sessao = Sessao(mandate_id, CICLO)
    proposta = {"opcaoId": OPCAO, "justificativa": f"Cenário de teste: {cenario}"}
    ajuste = loja.ajuste(SKU)
    try:
        if cenario == "confirmacao-perdida":
            loja.ajustar(SKU, {**ajuste, "perderConfirmacao": True})
        primeira = compras.executar("propor_compra", sessao, proposta)
        avisar(f"Primeira tentativa: {primeira['situacao']} {primeira.get('motivo') or ''}")
        repetida = compras.executar("propor_compra", sessao, proposta)
        avisar(f"Segunda tentativa:  {repetida['situacao']} {repetida.get('motivo') or ''}")
    finally:
        loja.ajustar(SKU, ajuste)

    final = repetida
    for _ in range(40):  # até 10 minutos: a rotina roda a cada minuto
        if final["situacao"] not in _EM_ANDAMENTO:
            break
        avisar("Aguardando o Reconciliador...")
        dormir(15)
        final = consultar(compras, mandate_id)
    return {"primeira": primeira, "repetida": repetida, "final": final}


def consultar(compras, mandate_id: str) -> dict:
    chaves = {"userId": USUARIO, "mandateId": mandate_id, "ciclo": CICLO}
    return compras.executar("consultar_compra", Sessao(mandate_id, CICLO), chaves)


def passou(cenario: str, r: dict) -> bool:
    if cenario == "bloqueada":
        return all(
            (r[c]["situacao"], r[c]["motivo"]) == ("REJEITADA", "ACIMA_DO_LIMITE")
            for c in ("primeira", "repetida")
        )
    esperada = "CONFIRMADA" if cenario == "concluida" else "PAGAMENTO_INCERTO"
    return r["primeira"]["situacao"] == esperada and r["final"]["situacao"] == "CONFIRMADA"


def principal() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("cenario", choices=["carteira", *CENARIOS])
    cenario = parser.parse_args().cenario

    saidas = ler_saidas()
    kms = boto3.client("kms", region_name=REGIAO)
    carteira = Carteira(kms, saida(saidas, "ChavesChaveCarteira"))
    s = saldos(carteira, RedeDePagamento("https://sepolia.base.org"))
    print(f"Carteira: {carteira.endereco}\nUSDC de teste: {s['usdc'] / 1e6}\nETH de teste:  {s['eth'] / 1e18}")
    falta = [ativo.upper() for ativo in ("usdc", "eth") if s[ativo] < s[f"{ativo}Minimo"]]
    if falta:
        print(f"Falta saldo de {' e '.join(falta)} na Base Sepolia.")
    if cenario == "carteira":
        return
    if falta and cenario != "bloqueada":
        raise SystemExit(1)

    dados = tabelas(saidas)
    compras = ComprasViaLambda(
        saida(saidas, "ComprasFuncao"),
        boto3.client(
            "lambda",
            region_name=REGIAO,
            config=Config(read_timeout=70, retries={"total_max_attempts": 1}),
        ),
    )
    loja = RepositorioDaLoja(
        boto3.resource("dynamodb", region_name=REGIAO).Table(saida(saidas, "Frente3TabelaFarmaciaAlfa"))
    )
    mandate_id = criar_autorizacao(
        dados,
        ChaveKms(kms, saida(saidas, "ChavesChavePlataforma")),
        ChaveKms(kms, saida(saidas, "ChavesChaveAgente")),
        datetime.now(timezone.utc),
        # Abaixo de qualquer oferta, para o backend ter de bloquear.
        1000 if cenario == "bloqueada" else LIMITE,
    )
    print(f"\nTarefa: {mandate_id}#{CICLO}")
    try:
        resultado = executar(cenario, mandate_id, compras, loja)
    finally:
        cancelar(dados, mandate_id)

    if cenario != "bloqueada":
        dossie = consultar(compras, mandate_id)
        print(f"\nPedido: {dossie['entregue']['codigo']}\nTransação: {dossie['pago']['explorador']}")
        print(f"Assinaturas e recibos válidos: {dossie['autorizado']['assinaturasValidas'] and dossie['recibosValidos']}")
        print("Eventos: " + " > ".join(e["tipo"] for e in dossie["eventos"]))
    certo = passou(cenario, resultado)
    print("\nCENÁRIO COMPROVADO" if certo else "\nO RESULTADO NÃO FOI O ESPERADO")
    raise SystemExit(0 if certo else 1)


if __name__ == "__main__":
    principal()
