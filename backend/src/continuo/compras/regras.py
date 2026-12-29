"""Regras de compra. Funções puras: sem rede, banco, relógio ou LLM.

Cada função retorna em silêncio quando a regra é respeitada e levanta
`Bloqueio` quando não é. Dado ausente ou malformado sempre bloqueia.
"""

import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from ap2.sdk.generated.open_checkout_mandate import AllowedMerchants, LineItems, OpenCheckoutMandate
from ap2.sdk.generated.open_payment_mandate import (
    AgentRecurrence,
    AllowedPayees,
    AmountRange,
    Budget,
    OpenPaymentMandate,
)

from continuo.compras.modelos import Bloqueio, Motivo, inteiro, para_data


@dataclass(frozen=True)
class Mandato:
    """O que o paciente autorizou, reunido dos três documentos assinados."""

    mandate_id: str
    user_id: str
    principio_ativo: str
    dosagem_mg: int | float
    forma: str
    quantidade: int
    aceita_generico: bool
    intervalo_minimo_dias: int
    preferencia: str
    skus: frozenset[str]
    farmacias: tuple[str, ...]
    max_por_compra: int
    max_total: int
    max_compras: int
    valido_de: datetime
    valido_ate: datetime


@dataclass(frozen=True)
class Consumo:
    """O que o mandato já gastou, incluindo reservas em andamento."""

    total: int = 0
    compras: int = 0
    ultima_compra: datetime | None = None


@dataclass(frozen=True)
class Oferta:
    oferta_id: str
    sku: str
    preco: int
    frete: int
    prazo_dias: int
    valida_ate: datetime

    @property
    def total(self) -> int:
        return self.preco + self.frete


# --- Leitura dos documentos ---------------------------------------------------


def _texto(valor) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError("Texto ausente")
    return valor


def _booleano(valor) -> bool:
    if type(valor) is not bool:
        raise ValueError("Booleano ausente")
    return valor


def _numero_positivo(valor) -> int | float:
    if type(valor) not in (int, float) or not valor > 0:
        raise ValueError("Número inválido")
    return valor


def _unica(mandato_aberto, tipo):
    """Restrição repetida ou ausente é ambígua, e por isso inválida."""
    achadas = [c for c in mandato_aberto.constraints if isinstance(c, tipo)]
    if len(achadas) != 1:
        raise ValueError(f"Esperava uma restrição {tipo.__name__}")
    return achadas[0]


def ler_mandato(checkout: OpenCheckoutMandate, pagamento: OpenPaymentMandate, r: dict) -> Mandato:
    """`r` são as regras do Contínuo, também assinadas, que o AP2 não representa."""
    try:
        itens = _unica(checkout, LineItems).items
        if len(itens) != 1 or itens[0].quantity != 1:
            raise ValueError("O mandato deve ter um único item")
        faixa, orcamento = _unica(pagamento, AmountRange), _unica(pagamento, Budget)
        if {faixa.currency, orcamento.currency} != {"BRL"}:
            raise ValueError("Moeda inesperada")
        lojas = [m.id for m in _unica(checkout, AllowedMerchants).allowed]
        recebedores = {m.id for m in _unica(pagamento, AllowedPayees).allowed}
        farmacias = tuple(loja for loja in lojas if loja in recebedores)
        if not farmacias:
            raise ValueError("Sem farmácias autorizadas")
        inicios = [inteiro(d) for d in (checkout.iat, pagamento.iat, r["iat"])]
        fins = [inteiro(d) for d in (checkout.exp, pagamento.exp, r["exp"])]
        return Mandato(
            mandate_id=_texto(r["mandateId"]),
            user_id=_texto(r["userId"]),
            principio_ativo=_texto(r["principioAtivo"]),
            dosagem_mg=_numero_positivo(r["dosagemMg"]),
            forma=_texto(r["forma"]),
            quantidade=inteiro(r["quantidade"], 1),
            aceita_generico=_booleano(r["aceitaGenerico"]),
            intervalo_minimo_dias=inteiro(r["intervaloMinimoDias"], 1),
            preferencia=r.get("preferencia") or "",
            skus=frozenset(i.id for i in itens[0].acceptable_items),
            farmacias=farmacias,
            max_por_compra=inteiro(faixa.max, 1),
            max_total=inteiro(int(orcamento.max * 100), 1),  # mesma conta do SDK
            max_compras=inteiro(_unica(pagamento, AgentRecurrence).max_occurrences, 1),
            valido_de=datetime.fromtimestamp(max(inicios), timezone.utc),
            valido_ate=datetime.fromtimestamp(min(fins), timezone.utc),
        )
    except (KeyError, TypeError, ValueError, AttributeError) as erro:
        raise Bloqueio(Motivo.MANDATO_INVALIDO, str(erro)) from erro


def ler_oferta(dados, sku: str, agora: datetime) -> Oferta:
    """Resposta fora do formato, de outro produto ou vencida conta como indisponível."""
    try:
        if dados["disponivel"] is not True:
            raise ValueError("Sem estoque na farmácia")
        if dados["sku"] != sku:
            raise ValueError("Oferta de outro produto")
        oferta = Oferta(
            oferta_id=_texto(dados["ofertaId"]),
            sku=sku,
            preco=inteiro(dados["precoCentavos"], 1),
            frete=inteiro(dados["freteCentavos"]),
            prazo_dias=inteiro(dados["prazoEntregaDias"]),
            valida_ate=para_data(dados["validaAte"]),
        )
        if oferta.valida_ate <= agora:
            raise ValueError("Oferta vencida")
        return oferta
    except (KeyError, TypeError, ValueError) as erro:
        raise Bloqueio(Motivo.OFERTA_INDISPONIVEL, str(erro)) from erro


# --- Verificações -------------------------------------------------------------


def verificar_vigencia(mandato: Mandato, situacao: str, agora: datetime) -> None:
    if situacao != "ATIVO":
        raise Bloqueio(Motivo.MANDATO_INATIVO, str(situacao))
    if not mandato.valido_de <= agora < mandato.valido_ate:
        raise Bloqueio(Motivo.MANDATO_FORA_DA_VALIDADE)


def verificar_farmacia(mandato: Mandato, farmacia_id: str) -> None:
    if farmacia_id not in mandato.farmacias:
        raise Bloqueio(Motivo.FARMACIA_NAO_AUTORIZADA, farmacia_id)


def _normalizar(texto) -> str:
    """Ignora acento, caixa e espaços extras. Não tenta corrigir nem aproximar nomes."""
    sem_acento = unicodedata.normalize("NFKD", _texto(texto)).encode("ascii", "ignore").decode()
    return " ".join(sem_acento.lower().split())


def verificar_produto(mandato: Mandato, produto: dict) -> None:
    """Compara campos do cadastro. Cadastro incompleto bloqueia, mesmo que a compra fosse válida."""
    try:
        retencao = _booleano(produto["retencaoReceita"])
        generico = _booleano(produto["generico"])
        diferencas = [
            nome
            for nome, igual in (
                (
                    "principioAtivo",
                    _normalizar(produto["principioAtivo"]) == _normalizar(mandato.principio_ativo),
                ),
                ("dosagemMg", _numero_positivo(produto["dosagemMg"]) == mandato.dosagem_mg),
                ("forma", _normalizar(produto["forma"]) == _normalizar(mandato.forma)),
                ("quantidade", inteiro(produto["quantidade"], 1) == mandato.quantidade),
            )
            if not igual
        ]
    except (KeyError, TypeError, ValueError) as erro:
        raise Bloqueio(Motivo.PRODUTO_NAO_EQUIVALENTE, "Cadastro incompleto") from erro

    if retencao:
        raise Bloqueio(Motivo.EXIGE_RETENCAO_DE_RECEITA)
    if diferencas:
        raise Bloqueio(Motivo.PRODUTO_NAO_EQUIVALENTE, "Diferente em: " + ", ".join(diferencas))
    if generico and not mandato.aceita_generico:
        raise Bloqueio(Motivo.GENERICO_NAO_ACEITO)
    if produto.get("sku") not in mandato.skus:
        raise Bloqueio(Motivo.PRODUTO_NAO_EQUIVALENTE, "Fora da lista assinada pelo paciente")


def verificar_valor(mandato: Mandato, valor: int, aprovado: int | None = None) -> None:
    """A aprovação afrouxa somente o limite por compra, e apenas para o valor exibido."""
    if aprovado is not None:
        if valor != aprovado:
            raise Bloqueio(
                Motivo.APROVACAO_INVALIDA, "O valor mudou desde a aprovação", permite_aprovacao=True
            )
    elif valor > mandato.max_por_compra:
        raise Bloqueio(
            Motivo.ACIMA_DO_LIMITE,
            f"{valor} > {mandato.max_por_compra} centavos",
            permite_aprovacao=True,
        )


def verificar_consumo(mandato: Mandato, consumo: Consumo, valor: int, agora: datetime) -> None:
    if consumo.compras >= mandato.max_compras:
        raise Bloqueio(Motivo.NUMERO_DE_COMPRAS_ATINGIDO)
    if consumo.total + valor > mandato.max_total:
        raise Bloqueio(Motivo.LIMITE_TOTAL_ATINGIDO)
    if consumo.ultima_compra is not None:
        liberada_em = consumo.ultima_compra + timedelta(days=mandato.intervalo_minimo_dias)
        if agora < liberada_em:
            raise Bloqueio(Motivo.INTERVALO_MINIMO, f"Nova compra a partir de {liberada_em:%Y-%m-%d}")
