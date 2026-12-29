"""Mandatos do AP2 com o SDK oficial, assinados por chaves do KMS.

`ChaveKms`, `emitir_mandatos_abertos` e `aprovar_excecao` são para uso do Serviço de
Mandatos (frente 1). O restante é usado pelo Serviço de Compras.
"""

import json
import os
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

import ap2.sdk.mandate as _sdk
from ap2.sdk.checkout_mandate_chain import CheckoutMandateChain
from ap2.sdk.constraints import MandateContext
from ap2.sdk.generated.checkout_mandate import CheckoutMandate
from ap2.sdk.generated.checkout_receipt import CheckoutReceipt
from ap2.sdk.generated.open_checkout_mandate import OpenCheckoutMandate
from ap2.sdk.generated.open_payment_mandate import OpenPaymentMandate
from ap2.sdk.generated.payment_mandate import PaymentMandate
from ap2.sdk.generated.payment_receipt import PaymentReceipt
from ap2.sdk.generated.types.checkout import Checkout
from ap2.sdk.jwt_helper import create_jwt, verify_jwt
from ap2.sdk.mandate import MandateClient
from ap2.sdk.payment_mandate_chain import PaymentMandateChain
from ap2.sdk.utils import compute_sha256_b64url
from cryptography.hazmat.primitives.serialization import load_der_public_key
from jwcrypto.jwk import JWK

from continuo.compras.modelos import Bloqueio, Motivo

# O SDK grava os mandatos em um arquivo de log. Eles contêm dados de saúde.
_sdk.LOG_FILE_PATH = os.devnull

INSTRUMENTO = {"id": "carteira-demo", "type": "usdc-base-sepolia"}
PROCESSADOR = "continuo-pagamentos"
_EMISSOR = "continuo"
_CABECALHO = {"alg": "ES256", "typ": "JWT"}
_cliente = MandateClient()


class _AssinaturaKms:
    """O pouco que a biblioteca de JWT usa de uma chave privada."""

    key_size = 256

    def __init__(self, kms, chave_id: str):
        self._kms, self._chave_id = kms, chave_id

    def sign(self, dados: bytes, _algoritmo) -> bytes:
        return self._kms.sign(
            KeyId=self._chave_id,
            Message=sha256(dados).digest(),
            MessageType="DIGEST",
            SigningAlgorithm="ECDSA_SHA_256",
        )["Signature"]


class ChaveKms(JWK):
    """Chave P-256 do KMS aceita pelo SDK. A parte privada não sai do KMS.

    Para apenas verificar, basta a permissão `kms:GetPublicKey`.
    """

    def __init__(self, kms, chave_id: str):
        publica = load_der_public_key(kms.get_public_key(KeyId=chave_id)["PublicKey"])
        super().__init__(**json.loads(JWK.from_pyca(publica).export_public()))
        object.__setattr__(self, "_assinatura", _AssinaturaKms(kms, chave_id))

    def get_op_key(self, operation=None, arg=None):
        return self._assinatura if operation == "sign" else super().get_op_key(operation, arg)

    def export(self, private_key=False, as_dict=False):
        return self.export_public(as_dict)


class _PagamentoAberto(OpenPaymentMandate):
    """O SDK assina o resultado de `model_dump`, mas não converte em texto o enum da recorrência."""

    def model_dump(self, **opcoes):
        return super().model_dump(**{**opcoes, "mode": "json"})


def _publica(chave: JWK) -> dict:
    return {c: v for c, v in chave.export_public(as_dict=True).items() if c in ("kty", "crv", "x", "y")}


def _segundos(data: datetime) -> int:
    return int(data.timestamp())


# --- Serviço de Mandatos (frente 1) ----------------------------------------------


def emitir_mandatos_abertos(
    regras: dict, limites: dict, chave_plataforma: JWK, chave_agente: JWK, inicio: datetime, fim: datetime
) -> dict:
    """Campos assinados do item em `Mandatos`. Chamar só depois do consentimento com MFA.

    regras: mandateId, userId, principioAtivo, dosagemMg, forma, quantidade, aceitaGenerico,
            intervaloMinimoDias e preferencia.
    limites: produtos [{sku, titulo}], farmacias [{id, nome}], maxPorCompraCentavos,
             maxTotalCentavos e maxCompras.
    """
    comum = {
        "cnf": {"jwk": _publica(chave_agente)},
        "iat": _segundos(inicio),
        "exp": _segundos(fim),
    }
    farmacias = [{"id": f["id"], "name": f["nome"]} for f in limites["farmacias"]]
    item = {
        "id": "medicamento",
        "acceptable_items": [{"id": p["sku"], "title": p["titulo"]} for p in limites["produtos"]],
        "quantity": 1,
    }
    checkout = OpenCheckoutMandate.model_validate(
        {
            "constraints": [
                {"type": "checkout.allowed_merchants", "allowed": farmacias},
                {"type": "checkout.line_items", "items": [item]},
            ],
            **comum,
        }
    )
    checkout_aberto = _cliente.create([checkout], chave_plataforma)
    referencia = compute_sha256_b64url(checkout_aberto)
    pagamento = _PagamentoAberto.model_validate(
        {
            "constraints": [
                {"type": "payment.reference", "conditional_transaction_id": referencia},
                {"type": "payment.allowed_payees", "allowed": farmacias},
                {"type": "payment.amount_range", "currency": "BRL", "max": limites["maxPorCompraCentavos"]},
                {
                    "type": "payment.agent_recurrence",
                    "frequency": "MONTHLY",
                    "max_occurrences": limites["maxCompras"],
                },
                # No SDK, o orçamento é em reais, e a faixa de valor é em centavos.
                {"type": "payment.budget", "currency": "BRL", "max": limites["maxTotalCentavos"] / 100},
            ],
            "payment_instrument": INSTRUMENTO,
            **comum,
        }
    )
    proprias = {
        **regras,
        "tipo": "regras-continuo",
        "checkoutAbertoHash": referencia,
        "iat": comum["iat"],
        "exp": comum["exp"],
    }
    return {
        "checkoutAberto": checkout_aberto,
        "pagamentoAberto": _cliente.create([pagamento], chave_plataforma),
        "regras": create_jwt(_CABECALHO, proprias, chave_plataforma),
    }


def aprovar_excecao(excecao: dict, chave_plataforma: JWK, inicio: datetime, fim: datetime) -> dict:
    """Mandatos já fechados, no modo Human Present. Chamar só depois do MFA para o valor exato.

    Devolve os campos a gravar na exceção, junto com `situacao: APROVADA`.
    """
    checkout, pagamento = _fechados(excecao["checkoutJwt"], inicio, fim)
    return {
        "checkoutMandate": _cliente.create([checkout], chave_plataforma),
        "paymentMandate": _cliente.create([pagamento], chave_plataforma),
    }


# --- Serviço de Compras (frente 2) -----------------------------------------------


def verificar_abertos(registro: dict, chave_plataforma: JWK) -> tuple:
    """Confere as três assinaturas e o vínculo entre os documentos. A validade fica com as regras."""
    try:
        checkout, pagamento = (
            _cliente.verify(
                registro[campo], chave_plataforma, tipo, clock_skew_seconds=10**10
            ).mandate_payload
            for campo, tipo in (
                ("checkoutAberto", OpenCheckoutMandate),
                ("pagamentoAberto", OpenPaymentMandate),
            )
        )
        regras = verify_jwt(registro["regras"], chave_plataforma)
        if (regras["tipo"], regras["mandateId"]) != ("regras-continuo", registro["mandateId"]):
            raise ValueError("regras de outro mandato")
        referencia = compute_sha256_b64url(registro["checkoutAberto"])
        vinculos = [
            c.conditional_transaction_id for c in pagamento.constraints if c.type == "payment.reference"
        ]
        if regras["checkoutAbertoHash"] != referencia or vinculos != [referencia]:
            raise ValueError("documentos de mandatos diferentes")
        return checkout, pagamento, regras
    except Exception as erro:  # o SDK e as bibliotecas usam exceções variadas
        raise Bloqueio(Motivo.MANDATO_INVALIDO, type(erro).__name__) from erro


@dataclass(frozen=True)
class Item:
    """O que está sendo comprado, com valores conferidos pelo backend."""

    referencia: str
    farmacia_id: str
    farmacia_nome: str
    sku: str
    titulo: str
    preco: int
    frete: int

    @property
    def total(self) -> int:
        return self.preco + self.frete


def assinar_checkout(item: Item, chave_farmacia: JWK) -> str:
    """Checkout assinado pela plataforma em nome da farmácia, que delegou esse papel."""
    checkout = Checkout.model_validate(
        {
            "id": item.referencia,
            "merchant": {"id": item.farmacia_id, "name": item.farmacia_nome},
            "line_items": [
                {
                    "id": "1",
                    "item": {"id": item.sku, "title": item.titulo, "price": item.preco},
                    "quantity": 1,
                    "totals": [{"type": "subtotal", "amount": item.preco}],
                }
            ],
            "status": "ready_for_complete",
            "currency": "BRL",
            "totals": [
                {"type": "subtotal", "amount": item.preco},
                {"type": "fulfillment", "amount": item.frete},
                {"type": "total", "amount": item.total},
            ],
            "links": [],
        }
    )
    return create_jwt(_CABECALHO, checkout.model_dump(mode="json", exclude_none=True), chave_farmacia)


def _ler_checkout(checkout_jwt: str) -> Checkout:
    return CheckoutMandateChain.extract_parsed_checkout_object(None, checkout_jwt)


def _fechados(checkout_jwt: str, inicio: datetime, fim: datetime) -> tuple[CheckoutMandate, PaymentMandate]:
    checkout = _ler_checkout(checkout_jwt)
    total = next(t.amount for t in checkout.totals if t.type == "total")
    identificador = compute_sha256_b64url(checkout_jwt)
    validade = {"iat": _segundos(inicio), "exp": _segundos(fim)}
    return (
        CheckoutMandate(checkout_jwt=checkout_jwt, checkout_hash=identificador, **validade),
        PaymentMandate.model_validate(
            {
                "transaction_id": identificador,
                "payee": checkout.merchant.model_dump(),
                "payment_amount": {"amount": total, "currency": checkout.currency},
                "payment_instrument": INSTRUMENTO,
                **validade,
            }
        ),
    )


def fechar_mandatos(
    registro: dict, checkout_jwt: str, chave_agente: JWK, inicio: datetime, fim: datetime
) -> dict:
    """Delega um passo a partir dos mandatos abertos. Só a chave citada neles é aceita."""
    checkout, pagamento = _fechados(checkout_jwt, inicio, fim)
    dados = _ler_checkout(checkout_jwt)
    return {
        "checkoutMandate": _cliente.present(
            chave_agente, registro["checkoutAberto"], [checkout], nonce=dados.id, aud=dados.merchant.id
        ),
        "paymentMandate": _cliente.present(
            chave_agente, registro["pagamentoAberto"], [pagamento], nonce=dados.id, aud=PROCESSADOR
        ),
    }


def verificar_fechados(
    fechados: dict,
    checkout_jwt: str,
    item: Item,
    chave_plataforma: JWK,
    chave_farmacia: JWK,
    agora: datetime,
    abertos: dict | None = None,
    gasto: int = 0,
    usos: int = 0,
) -> None:
    """Última barreira antes da carteira. `abertos` é None na aprovação com o paciente presente."""
    try:
        verify_jwt(checkout_jwt, chave_farmacia)
        if abertos:
            checkout, pagamento, violacoes = _verificar_cadeias(
                fechados, checkout_jwt, item, chave_plataforma, agora, abertos, gasto, usos
            )
        else:
            violacoes = []
            checkout, pagamento = (
                _cliente.verify(
                    fechados[campo],
                    chave_plataforma,
                    tipo,
                    current_time=_segundos(agora),
                    clock_skew_seconds=0,
                ).mandate_payload
                for campo, tipo in (
                    ("checkoutMandate", CheckoutMandate),
                    ("paymentMandate", PaymentMandate),
                )
            )
    except Exception as erro:
        raise Bloqueio(Motivo.MANDATO_FECHADO_INVALIDO, type(erro).__name__) from erro

    # O SDK confere as restrições. O vínculo com esta compra é conferido aqui.
    identificador = compute_sha256_b64url(checkout_jwt)
    dados = _ler_checkout(checkout_jwt)
    totais = {t.type: t.amount for t in dados.totals}
    esperado = {
        "checkout": checkout.checkout_jwt == checkout_jwt and checkout.checkout_hash == identificador,
        "transacao": pagamento.transaction_id == identificador,
        "pedido": dados.id == item.referencia,
        "farmacia": dados.merchant.id == pagamento.payee.id == item.farmacia_id,
        "produto": [linha.item.id for linha in dados.line_items] == [item.sku],
        "valor": totais.get("total") == pagamento.payment_amount.amount == item.total,
        "moeda": dados.currency == pagamento.payment_amount.currency == "BRL",
        "instrumento": pagamento.payment_instrument.id == INSTRUMENTO["id"],
        "validade": None not in (checkout.exp, pagamento.exp),
    }
    violacoes += [campo for campo, confere in esperado.items() if not confere]
    if violacoes:
        raise Bloqueio(Motivo.MANDATO_FECHADO_INVALIDO, "; ".join(violacoes))


def _verificar_cadeias(fechados, checkout_jwt, item, chave_plataforma, agora, abertos, gasto, usos):
    def verificar(token: str, destino: str) -> list[dict]:
        return _cliente.verify(
            token,
            lambda _: chave_plataforma,
            expected_aud=destino,
            expected_nonce=item.referencia,
            current_time=_segundos(agora),
        )

    checkout = CheckoutMandateChain.parse(verificar(fechados["checkoutMandate"], item.farmacia_id))
    pagamento = PaymentMandateChain.parse(verificar(fechados["paymentMandate"], PROCESSADOR))
    identificador = compute_sha256_b64url(checkout_jwt)
    violacoes = checkout.verify(expected_checkout_hash=identificador, checkout_jwt=checkout_jwt)
    violacoes += pagamento.verify(
        expected_transaction_id=identificador,
        expected_open_checkout_hash=compute_sha256_b64url(abertos["checkoutAberto"]),
        mandate_context=MandateContext(total_amount=gasto, total_uses=usos),
    )
    return checkout.closed_mandate, pagamento.closed_mandate, violacoes


def _referencia(mandato_fechado: str) -> str:
    return compute_sha256_b64url(_cliente.get_closed_mandate_jwt(mandato_fechado))


def emitir_recibos(
    fechados: dict,
    referencia: str,
    farmacia_id: str,
    chave: JWK,
    agora: datetime,
    transacao: str | None = None,
    codigo: str | None = None,
    erro: str | None = None,
) -> dict:
    """Recibos assinados que apontam para os mandatos fechados. Com `erro`, registram a falha."""
    base = {"iat": _segundos(agora), "status": "Error" if erro else "Success"}
    if erro:
        base |= {"error": erro, "error_description": "O pagamento não foi concluído."}
    pagamento = PaymentReceipt.model_validate(
        {
            **base,
            "iss": _EMISSOR,
            "reference": _referencia(fechados["paymentMandate"]),
            "payment_id": referencia,
            "psp_confirmation_id": transacao,
            "network_confirmation_id": transacao,
        }
    )
    checkout = CheckoutReceipt.model_validate(
        {
            **base,
            "iss": farmacia_id,
            "reference": _referencia(fechados["checkoutMandate"]),
            "order_id": codigo,
        }
    )
    return {
        nome: create_jwt(_CABECALHO, recibo.model_dump(exclude_none=True), chave)
        for nome, recibo in (("pagamento", pagamento), ("checkout", checkout))
    }


def assinatura_valida(jwt: str, chave: JWK) -> bool:
    try:
        verify_jwt(jwt, chave)
        return True
    except Exception:
        return False
