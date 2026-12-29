"""Tipos e códigos compartilhados pelo Serviço de Compras."""

from datetime import datetime, timezone
from enum import StrEnum

FORMATO_DATA = "%Y-%m-%dT%H:%M:%SZ"


class Motivo(StrEnum):
    """Por que uma ação foi recusada. Os códigos chegam ao agente e às telas."""

    MANDATO_INEXISTENTE = "MANDATO_INEXISTENTE"
    MANDATO_INVALIDO = "MANDATO_INVALIDO"
    MANDATO_INATIVO = "MANDATO_INATIVO"
    MANDATO_FORA_DA_VALIDADE = "MANDATO_FORA_DA_VALIDADE"
    OPCAO_NAO_PERMITIDA = "OPCAO_NAO_PERMITIDA"
    FARMACIA_NAO_AUTORIZADA = "FARMACIA_NAO_AUTORIZADA"
    PRODUTO_NAO_EQUIVALENTE = "PRODUTO_NAO_EQUIVALENTE"
    GENERICO_NAO_ACEITO = "GENERICO_NAO_ACEITO"
    EXIGE_RETENCAO_DE_RECEITA = "EXIGE_RETENCAO_DE_RECEITA"
    OFERTA_INDISPONIVEL = "OFERTA_INDISPONIVEL"
    ACIMA_DO_LIMITE = "ACIMA_DO_LIMITE"
    LIMITE_TOTAL_ATINGIDO = "LIMITE_TOTAL_ATINGIDO"
    NUMERO_DE_COMPRAS_ATINGIDO = "NUMERO_DE_COMPRAS_ATINGIDO"
    INTERVALO_MINIMO = "INTERVALO_MINIMO"
    APROVACAO_INVALIDA = "APROVACAO_INVALIDA"
    PEDIDO_DIVERGENTE = "PEDIDO_DIVERGENTE"
    MANDATO_FECHADO_INVALIDO = "MANDATO_FECHADO_INVALIDO"
    ESTOQUE_DESCONHECIDO = "ESTOQUE_DESCONHECIDO"
    ESTOQUE_PODE_ACABAR = "ESTOQUE_PODE_ACABAR"
    CONFLITO = "CONFLITO"
    FALHA_ANTES_DO_PAGAMENTO = "FALHA_ANTES_DO_PAGAMENTO"


# O agente não resolve estes: insistir no mesmo ciclo não muda nada.
ENCERRAM_O_CICLO = frozenset(
    {
        Motivo.MANDATO_INEXISTENTE,
        Motivo.MANDATO_INVALIDO,
        Motivo.MANDATO_INATIVO,
        Motivo.MANDATO_FORA_DA_VALIDADE,
        Motivo.NUMERO_DE_COMPRAS_ATINGIDO,
        Motivo.INTERVALO_MINIMO,
        Motivo.ESTOQUE_DESCONHECIDO,
    }
)

# O mandato foi todo usado: só o paciente resolve, criando outro.
EXIGEM_NOVO_MANDATO = frozenset({Motivo.LIMITE_TOTAL_ATINGIDO, Motivo.NUMERO_DE_COMPRAS_ATINGIDO})


class Situacao(StrEnum):
    """Estados de uma compra. Só LIBERADA permite nova tentativa no mesmo ciclo."""

    RESERVADA = "RESERVADA"  # saldo reservado, nada enviado à rede
    PAGAMENTO_PENDENTE = "PAGAMENTO_PENDENTE"  # gravado antes do envio
    PAGAMENTO_INCERTO = "PAGAMENTO_INCERTO"  # sem confirmação completa
    CONFIRMADA = "CONFIRMADA"  # pago na rede e confirmado pela farmácia
    PENDENCIA = "PENDENCIA"  # pago, mas a farmácia recusou: exige pessoa
    LIBERADA = "LIBERADA"  # reserva desfeita com segurança


class Bloqueio(Exception):
    """Uma regra impediu a compra. Nenhum pagamento foi enviado."""

    def __init__(self, motivo: Motivo, detalhe: str = "", permite_aprovacao: bool = False):
        super().__init__(f"{motivo}: {detalhe}")
        self.motivo = motivo
        self.detalhe = detalhe
        self.permite_aprovacao = permite_aprovacao


def agora_utc() -> datetime:
    return datetime.now(timezone.utc)


def para_texto(data: datetime) -> str:
    return data.astimezone(timezone.utc).strftime(FORMATO_DATA)


def para_data(texto) -> datetime:
    """Aceita apenas UTC no formato do contrato. Levanta ValueError no restante."""
    if not isinstance(texto, str):
        raise ValueError("Data ausente")
    return datetime.strptime(texto, FORMATO_DATA).replace(tzinfo=timezone.utc)


def inteiro(valor, minimo: int = 0) -> int:
    """Dinheiro e contagens são inteiros. Recusa bool, float e texto."""
    if type(valor) is not int or valor < minimo:
        raise ValueError(f"Inteiro inválido: {valor!r}")
    return valor
