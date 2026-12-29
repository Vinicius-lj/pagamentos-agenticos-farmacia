"""DynamoDB: reserva atômica, transições de estado e auditoria."""

import uuid
from datetime import datetime
from decimal import Decimal

from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

from continuo.compras.modelos import Situacao, para_data, para_texto
from continuo.compras.regras import Consumo



class CicloJaComprado(Exception):
    """Outra execução reservou este mandato e ciclo primeiro."""


class EstadoMudou(Exception):
    """A condição da escrita não vale mais. Nada foi alterado."""


def _simples(valor):
    """Troca Decimal por int ou float para que as regras vejam os tipos do contrato."""
    if isinstance(valor, Decimal):
        return int(valor) if valor == valor.to_integral_value() else float(valor)
    if isinstance(valor, dict):
        return {k: _simples(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_simples(v) for v in valor]
    return valor


def consumo_do(registro: dict) -> Consumo:
    ultima = registro.get("ultimaCompraEm")
    return Consumo(
        total=registro.get("totalGastoCentavos", 0),
        compras=registro.get("quantidadeCompras", 0),
        ultima_compra=para_data(ultima) if ultima else None,
    )


# Trava da carteira, guardada na tabela de compras. '#' não aparece em um mandateId.
_TRAVA = {"mandateId": "#carteira", "ciclo": "trava"}
_DOCUMENTOS = ("checkoutAberto", "pagamentoAberto", "regras")


class Repositorio:
    def __init__(self, dynamodb, tabelas: dict[str, str]):
        self._nomes = tabelas
        self._t = {chave: dynamodb.Table(nome) for chave, nome in tabelas.items()}
        self._cliente = dynamodb.meta.client

    # --- Leitura ---

    def _obter(self, tabela: str, chave: dict) -> dict | None:
        item = self._t[tabela].get_item(Key=chave, ConsistentRead=True).get("Item")
        return _simples(item) if item else None

    def mandato(self, mandate_id: str) -> dict | None:
        return self._obter("mandatos", {"mandateId": mandate_id})

    def farmacia(self, farmacia_id: str) -> dict | None:
        return self._obter("farmacias", {"farmaciaId": farmacia_id})

    def produto(self, sku: str) -> dict | None:
        return self._obter("produtos", {"sku": sku})

    def compra(self, mandate_id: str, ciclo: str) -> dict | None:
        return self._obter("compras", {"mandateId": mandate_id, "ciclo": ciclo})

    def excecao(self, excecao_id: str) -> dict | None:
        return self._obter("excecoes", {"excecaoId": excecao_id})

    def estoque(self, mandate_id: str) -> dict | None:
        return self._obter("estoques", {"mandateId": mandate_id})

    def ultima_confirmada(self, mandate_id: str) -> dict | None:
        """A compra confirmada mais recente, para comparar preço e laboratório."""
        itens = _simples(
            self._t["compras"].query(KeyConditionExpression=Key("mandateId").eq(mandate_id))["Items"]
        )
        confirmadas = [c for c in itens if c["situacao"] == Situacao.CONFIRMADA]
        return max(confirmadas, key=lambda c: c["reservadaEm"], default=None)

    def _varrer(self, tabela: str, **filtro) -> list[dict]:
        itens, extra = [], {}
        while True:
            pagina = self._t[tabela].scan(**filtro, **extra)
            itens += pagina["Items"]
            if "LastEvaluatedKey" not in pagina:
                return _simples(itens)
            extra = {"ExclusiveStartKey": pagina["LastEvaluatedKey"]}

    def produtos(self) -> list[dict]:
        return self._varrer("produtos")  # catálogo pequeno no MVP

    def compras_em_aberto(self) -> list[dict]:
        fechadas = (Situacao.CONFIRMADA, Situacao.LIBERADA)
        abertas = [s for s in Situacao if s not in fechadas]
        return self._varrer(
            "compras", FilterExpression=Attr("situacao").is_in(abertas), ConsistentRead=True
        )

    def entregas_previstas(self, ate: str) -> list[dict]:
        return self._varrer(
            "compras",
            FilterExpression=Attr("situacao").eq(Situacao.CONFIRMADA)
            & Attr("entregueEm").not_exists()
            & Attr("entregaPrevista").lte(ate),
        )

    def consultas_agendadas(self, ate: str) -> list[dict]:
        return self._varrer(
            "mandatos",
            FilterExpression=Attr("situacao").eq("ATIVO") & Attr("proximaConsultaEm").lte(ate),
        )

    def eventos(self, task_id: str) -> list[dict]:
        return _simples(
            self._t["eventos"].query(KeyConditionExpression=Key("taskId").eq(task_id))["Items"]
        )

    # --- Escrita ---

    def registrar_evento(self, task_id: str, tipo: str, em: datetime, **dados) -> None:
        self._t["eventos"].put_item(
            Item={
                "taskId": task_id,
                "ordem": f"{em:%Y-%m-%dT%H:%M:%S.%fZ}#{uuid.uuid4().hex[:8]}",
                "tipo": tipo,
                "dados": dados,
            }
        )

    def registrar_excecao(self, excecao: dict) -> None:
        """Repetir a mesma exceção não recria nem reabre a decisão do paciente."""
        self._tentar(
            self._t["excecoes"].put_item,
            Item=excecao,
            ConditionExpression=Attr("excecaoId").not_exists(),
        )

    def _tentar(self, operacao, **argumentos) -> bool:
        """False quando a condição da escrita não é atendida."""
        try:
            operacao(**argumentos)
            return True
        except ClientError as erro:
            if erro.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            return False

    def travar_carteira(self, dono: str, em: datetime) -> bool:
        """Uma transação por vez. A trava vence sozinha se a Lambda cair."""
        agora = int(em.timestamp())
        return self._tentar(
            self._t["compras"].put_item,
            Item={**_TRAVA, "situacao": "TRAVA", "dono": dono, "venceEm": agora + 60},
            ConditionExpression=Attr("ciclo").not_exists() | Attr("venceEm").lte(agora),
        )

    def soltar_carteira(self, dono: str) -> None:
        self._tentar(
            self._t["compras"].delete_item, Key=_TRAVA, ConditionExpression=Attr("dono").eq(dono)
        )

    def agendar_consulta(self, mandate_id: str, ciclo: str, quando: datetime) -> bool:
        return self._tentar(
            self._t["mandatos"].update_item,
            Key={"mandateId": mandate_id},
            UpdateExpression="SET proximaConsultaEm = :q, proximaConsultaCiclo = :c",
            ConditionExpression=Attr("situacao").eq("ATIVO"),
            ExpressionAttributeValues={":q": para_texto(quando), ":c": ciclo},
        )

    def concluir_consulta(self, mandato: dict) -> None:
        self._tentar(
            self._t["mandatos"].update_item,
            Key={"mandateId": mandato["mandateId"]},
            UpdateExpression="REMOVE proximaConsultaEm, proximaConsultaCiclo",
            ConditionExpression=Attr("proximaConsultaEm").eq(mandato["proximaConsultaEm"]),
        )

    def registrar_entrega(self, compra: dict, estoque: dict, comprimidos: int, em: datetime) -> bool:
        """Soma ao estoque uma única vez. False se já foi registrada ou se o estoque mudou."""
        agora = para_texto(em)
        motivos = self._transacao(
            [
                self._item(
                    "Update",
                    "compras",
                    {"mandateId": compra["mandateId"], "ciclo": compra["ciclo"]},
                    "situacao = :confirmada AND attribute_not_exists(entregueEm)",
                    {":confirmada": Situacao.CONFIRMADA, ":agora": agora},
                    "SET entregueEm = :agora",
                ),
                self._item(
                    "Update",
                    "estoques",
                    {"mandateId": compra["mandateId"]},
                    "medidoEm = :lido AND comprimidos = :antes",
                    {
                        ":lido": estoque["medidoEm"],
                        ":antes": estoque["comprimidos"],
                        ":novo": comprimidos,
                        ":agora": agora,
                    },
                    "SET comprimidos = :novo, medidoEm = :agora",
                ),
            ]
        )
        return motivos is None

    def _transacao(self, itens: list[dict]) -> list[str] | None:
        """None se confirmou. Senão, o motivo do cancelamento de cada item."""
        try:
            self._cliente.transact_write_items(TransactItems=itens)
            return None
        except ClientError as erro:
            if erro.response["Error"]["Code"] != "TransactionCanceledException":
                raise
            return [r.get("Code", "None") for r in erro.response.get("CancellationReasons", [])]

    def _item(self, operacao: str, tabela: str, chave: dict, condicao: str, valores: dict, atualizacao=None):
        # O cliente do resource já converte os tipos Python.
        dados = {
            "TableName": self._nomes[tabela],
            "Key": chave,
            "ConditionExpression": condicao,
            "ExpressionAttributeValues": valores,
        }
        if atualizacao:
            dados["UpdateExpression"] = atualizacao
        return {operacao: dados}

    def reservar(self, compra: dict, mandato: dict, aprovacao: dict | None) -> None:
        """Compra, saldo e aprovação mudam juntos ou nada muda.

        As regras foram avaliadas sobre `mandato`. A transação só vale se ele continuar
        idêntico ao que foi lido: ativo, com os mesmos documentos e os mesmos contadores.
        """
        valores = {
            ":ativo": "ATIVO",
            ":novo_total": mandato.get("totalGastoCentavos", 0) + compra["valorCentavos"],
            ":novas_compras": mandato.get("quantidadeCompras", 0) + 1,
            ":agora": compra["reservadaEm"],
        }
        condicoes = ["situacao = :ativo"]
        for campo in (*_DOCUMENTOS, "totalGastoCentavos", "quantidadeCompras", "ultimaCompraEm"):
            if mandato.get(campo) is None:
                condicoes.append(f"attribute_not_exists({campo})")
            else:
                valores[f":lido_{campo}"] = mandato[campo]
                condicoes.append(f"{campo} = :lido_{campo}")
        itens = [
            {
                "Put": {
                    "TableName": self._nomes["compras"],
                    "Item": compra,
                    "ConditionExpression": "attribute_not_exists(ciclo) OR situacao = :liberada",
                    "ExpressionAttributeValues": {":liberada": Situacao.LIBERADA},
                }
            },
            self._item(
                "Update",
                "mandatos",
                {"mandateId": mandato["mandateId"]},
                " AND ".join(condicoes),
                valores,
                "SET totalGastoCentavos = :novo_total, quantidadeCompras = :novas_compras,"
                " ultimaCompraEm = :agora",
            ),
        ]
        if aprovacao:
            itens.append(
                self._item(
                    "Update",
                    "excecoes",
                    {"excecaoId": aprovacao["excecaoId"]},
                    "situacao = :aprovada AND paymentMandate = :lido",
                    {
                        ":aprovada": "APROVADA",
                        ":lido": aprovacao["paymentMandate"],
                        ":usada": "USADA",
                    },
                    "SET situacao = :usada",
                )
            )
        motivos = self._transacao(itens)
        if motivos is None:
            return
        if motivos and motivos[0] == "ConditionalCheckFailed":
            raise CicloJaComprado
        raise EstadoMudou

    def _mudar_compra(self, compra: dict, de: list, para: Situacao, em: datetime, campos: dict) -> dict:
        """A condição inclui a tentativa: uma execução atrasada não mexe na reserva de outra."""
        campos = {**campos, "situacao": para, "atualizadaEm": para_texto(em)}
        valores = {f":de{i}": s for i, s in enumerate(de)} | {":tentativa": compra["tentativa"]}
        origem = ", ".join(f":de{i}" for i in range(len(de)))
        valores |= {f":{k}": v for k, v in campos.items()}
        return self._item(
            "Update",
            "compras",
            {"mandateId": compra["mandateId"], "ciclo": compra["ciclo"]},
            f"tentativa = :tentativa AND situacao IN ({origem})",
            valores,
            "SET " + ", ".join(f"{k} = :{k}" for k in campos),
        )

    def marcar_envio(self, compra: dict, em: datetime, **campos) -> None:
        """Gravado antes de o pagamento sair. Uma revogação até aqui ainda impede o envio."""
        motivos = self._transacao(
            [
                self._mudar_compra(
                    compra, [Situacao.RESERVADA], Situacao.PAGAMENTO_PENDENTE, em, campos
                ),
                self._item(
                    "ConditionCheck",
                    "mandatos",
                    {"mandateId": compra["mandateId"]},
                    "situacao = :ativo",
                    {":ativo": "ATIVO"},
                ),
            ]
        )
        if motivos is not None:
            raise EstadoMudou

    def transicionar(self, compra: dict, de: list, para: Situacao, em: datetime, **campos) -> None:
        if self._transacao([self._mudar_compra(compra, de, para, em, campos)]) is not None:
            raise EstadoMudou

    def liberar(self, compra: dict, de: list, em: datetime, motivo: str, **campos) -> None:
        """Desfaz a reserva uma única vez, mesmo que o mandato já tenha sido revogado."""
        valores = {":menos_valor": -compra["valorCentavos"], ":menos_um": -1}
        if compra.get("ultimaCompraAnterior"):
            atualizacao = "SET ultimaCompraEm = :anterior ADD "
            valores[":anterior"] = compra["ultimaCompraAnterior"]
        else:
            atualizacao = "REMOVE ultimaCompraEm ADD "
        itens = [
            self._mudar_compra(compra, de, Situacao.LIBERADA, em, {**campos, "motivo": motivo}),
            {
                "Update": {
                    "TableName": self._nomes["mandatos"],
                    "Key": {"mandateId": compra["mandateId"]},
                    "UpdateExpression": atualizacao
                    + "totalGastoCentavos :menos_valor, quantidadeCompras :menos_um",
                    "ExpressionAttributeValues": valores,
                }
            },
        ]
        aprovacao = self.excecao(compra["excecaoId"]) if compra.get("excecaoId") else None
        if aprovacao and aprovacao["situacao"] == "USADA":
            # Volta a valer para nova tentativa, com a mesma validade curta.
            itens.append(
                self._item(
                    "Update",
                    "excecoes",
                    {"excecaoId": aprovacao["excecaoId"]},
                    "situacao = :usada",
                    {":usada": "USADA", ":aprovada": "APROVADA"},
                    "SET situacao = :aprovada",
                )
            )
        if self._transacao(itens) is not None:
            raise EstadoMudou
