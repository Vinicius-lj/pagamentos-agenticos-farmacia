"""Confere o que o paciente preencheu. Funções puras: sem banco, rede ou relógio."""

from datetime import date, datetime, time, timedelta, timezone

BRASILIA = timezone(timedelta(hours=-3))
VALIDADE_MAXIMA_DIAS = 366
# Folga para a próxima compra sair antes de a caixa acabar.
FOLGA_DIAS = 5


class PedidoInvalido(Exception):
    """A mensagem é mostrada ao paciente."""


def _inteiro(dados: dict, campo: str, minimo: int, maximo: int) -> int:
    valor = dados.get(campo)
    if type(valor) is not int or not minimo <= valor <= maximo:
        raise PedidoInvalido(f"{campo} deve ser um número inteiro entre {minimo} e {maximo}.")
    return valor


def _validade(texto, hoje: date) -> datetime:
    """O mandato vale até o fim do dia escolhido, no horário de Brasília."""
    try:
        dia = date.fromisoformat(texto)
    except (TypeError, ValueError):
        raise PedidoInvalido("validoAte deve ser uma data no formato AAAA-MM-DD.") from None
    if not hoje < dia <= hoje + timedelta(days=VALIDADE_MAXIMA_DIAS):
        raise PedidoInvalido("A validade deve ser uma data futura, de até um ano.")
    return datetime.combine(dia, time(23, 59, 59), BRASILIA).astimezone(timezone.utc)


def equivalentes(escolhido: dict, produtos: list[dict], aceita_generico: bool) -> list[dict]:
    """Mesmo princípio ativo, dosagem, forma e quantidade. Nunca inclui item com retenção de receita."""
    iguais = ("principioAtivo", "dosagemMg", "forma", "quantidade")
    return sorted(
        (
            p
            for p in produtos
            if all(p[c] == escolhido[c] for c in iguais)
            and not p["retencaoReceita"]
            and (aceita_generico or not p["generico"])
        ),
        key=lambda p: p["sku"],
    )


def conferir(dados: dict, produtos: list[dict], farmacias: list[dict], agora: datetime) -> dict:
    """Devolve o resumo que será mostrado, confirmado e assinado, sem nada além dele."""
    if not isinstance(dados, dict):
        raise PedidoInvalido("Pedido inválido.")
    produto = next((p for p in produtos if p["sku"] == dados.get("sku")), None)
    if produto is None:
        raise PedidoInvalido("Medicamento não encontrado.")
    if produto["retencaoReceita"]:
        raise PedidoInvalido("Este medicamento exige retenção de receita e não pode ser automatizado.")

    aceita_generico = dados.get("aceitaGenerico")
    if type(aceita_generico) is not bool:
        raise PedidoInvalido("Informe se aceita genérico.")
    aceitos = equivalentes(produto, produtos, aceita_generico)
    if produto not in aceitos:
        raise PedidoInvalido("O medicamento escolhido é genérico. Aceite genéricos ou escolha outro.")

    pedidas = dados.get("farmaciaIds")
    if not isinstance(pedidas, list) or not pedidas:
        raise PedidoInvalido("Escolha ao menos uma farmácia.")
    escolhidas = [f for f in farmacias if f["farmaciaId"] in pedidas]
    if len(escolhidas) != len(pedidas):
        raise PedidoInvalido("Farmácia não encontrada ou repetida.")

    preferencia = dados.get("preferencia") or ""
    if not isinstance(preferencia, str) or len(preferencia) > 300:
        raise PedidoInvalido("A preferência deve ter até 300 caracteres.")

    consumo = _inteiro(dados, "consumoDiario", 1, 10)
    por_compra = _inteiro(dados, "maxPorCompraCentavos", 100, 100_000)
    compras = _inteiro(dados, "maxCompras", 1, 12)
    validade = _validade(dados.get("validoAte"), agora.astimezone(BRASILIA).date())
    return {
        "sku": produto["sku"],
        "titulo": produto["titulo"],
        **{c: produto[c] for c in ("principioAtivo", "dosagemMg", "forma", "quantidade")},
        "aceitaGenerico": aceita_generico,
        "produtosAceitos": [
            {"sku": p["sku"], "titulo": p["titulo"], "laboratorio": p.get("laboratorio", "")} for p in aceitos
        ],
        "farmacias": [
            {"farmaciaId": f["farmaciaId"], "nome": f["nome"]}
            for f in sorted(escolhidas, key=lambda f: f["farmaciaId"])
        ],
        "consumoDiario": consumo,
        "comprimidosEmCasa": _inteiro(dados, "comprimidosEmCasa", 0, 1000),
        "maxPorCompraCentavos": por_compra,
        "maxTotalCentavos": _inteiro(dados, "maxTotalCentavos", por_compra, por_compra * compras),
        "maxCompras": compras,
        "intervaloMinimoDias": max(produto["quantidade"] // consumo - FOLGA_DIAS, 1),
        "validoAte": validade.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "preferencia": preferencia.strip(),
    }
