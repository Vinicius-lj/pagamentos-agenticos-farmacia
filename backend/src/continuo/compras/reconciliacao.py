"""Rotina de um em um minuto: compras sem desfecho, entregas e novas consultas. Nunca paga."""

import logging
from datetime import timedelta

from continuo.compras import ap2
from continuo.compras.modelos import Situacao, para_data, para_texto
from continuo.compras.repositorio import EstadoMudou
from continuo.compras.servico import ENVIADAS, ServicoDeCompras, estoque_em_dias
from continuo.farmacias.cliente import PedidoIncerto
from continuo.rede import SemResposta

log = logging.getLogger(__name__)

# Tempo para a execução original terminar sozinha (a Lambda tem limite de 1 minuto).
_FOLGA = timedelta(minutes=2)


class Reconciliador:
    def __init__(self, servico: ServicoDeCompras, iniciar_ciclo=None):
        self._servico = servico
        self._repo = servico.repo
        self._iniciar_ciclo = iniciar_ciclo

    def executar(self) -> dict:
        agora = self._servico.agora()
        tarefas = [(self.conciliar, c) for c in self._repo.compras_em_aberto()]
        tarefas += [(self.entregar, c) for c in self._repo.entregas_previstas(f"{agora:%Y-%m-%d}")]
        if self._iniciar_ciclo:
            tarefas += [(self._retomar, m) for m in self._repo.consultas_agendadas(para_texto(agora))]
        resultados = {}
        for tarefa, registro in tarefas:
            try:
                resultado = tarefa(registro)
            except (SemResposta, PedidoIncerto, EstadoMudou):
                resultado = "AGUARDAR"
            except Exception as erro:  # um registro com problema não impede os outros
                log.error("falha na rotina: %s", type(erro).__name__)
                resultado = "ERRO"
            resultados[resultado] = resultados.get(resultado, 0) + 1
        return resultados

    def conciliar(self, compra: dict) -> str:
        recente = self._servico.agora() - para_data(compra["atualizadaEm"]) < _FOLGA
        if compra["situacao"] == Situacao.RESERVADA:
            if recente:
                return "AGUARDAR"
            # Sem marcar_envio, nada saiu. A condição da escrita impede um envio atrasado.
            return self._liberar(compra, [Situacao.RESERVADA], "ABANDONADA")
        if compra["situacao"] == Situacao.PAGAMENTO_PENDENTE and recente:
            return "AGUARDAR"

        resultado, transacao = self._servico.rede.buscar_pagamento(
            compra["autorizacao"], compra["blocoInicial"]
        )
        if resultado == "NAO_ENCONTRADO":
            return "AGUARDAR"
        if resultado == "IMPOSSIVEL":
            recibos = ap2.emitir_recibos(
                compra,
                compra["referencia"],
                compra["farmaciaId"],
                self._servico.chaves.farmacia,
                self._servico.agora(),
                erro="payment_not_settled",
            )
            return self._liberar(compra, ENVIADAS, "NAO_LIQUIDADO", recibos=recibos)
        return self._concluir(compra, transacao)

    def _concluir(self, compra: dict, transacao: str) -> str:
        """O dinheiro saiu. Falta só a farmácia reconhecer o pedido, sem pagar de novo."""
        pedidos = self._servico.lojas.pedidos(self._repo.farmacia(compra["farmaciaId"]))
        status, pedido = pedidos.consultar(compra["referencia"])
        if status != 200 or not self._servico.pedido_confere(compra, pedido, transacao):
            status, pedido = pedidos.informar_pagamento(
                compra["referencia"], compra["ofertaId"], transacao
            )
        if status == 200 and self._servico.pedido_confere(compra, pedido, transacao):
            self._servico.confirmar(compra, pedido, transacao)
            return "CONFIRMADA"
        return self._pendencia(compra, transacao)

    def _liberar(self, compra: dict, de: list, motivo: str, **campos) -> str:
        self._repo.liberar(compra, de, self._servico.agora(), motivo, **campos)
        self._evento(compra, "RESERVA_LIBERADA", motivo=motivo)
        return "LIBERADA"

    def _pendencia(self, compra: dict, transacao: str) -> str:
        """O saldo continua reservado e o ciclo continua ocupado até uma pessoa resolver."""
        if compra["situacao"] == Situacao.PENDENCIA:
            return "PENDENCIA"
        agora, motivo = self._servico.agora(), "PAGO_SEM_PEDIDO"
        self._repo.transicionar(
            compra, ENVIADAS, Situacao.PENDENCIA, agora, motivo=motivo, transacao=transacao
        )
        self._repo.registrar_excecao(
            {
                "excecaoId": f"{compra['mandateId']}#{compra['ciclo']}#{motivo}",
                "tipo": motivo,
                "situacao": "PENDENTE",
                "transacao": transacao,
                "criadaEm": para_texto(agora),
                **{c: compra[c] for c in ("mandateId", "ciclo", "userId", "valorCentavos")},
            }
        )
        self._evento(compra, "PENDENCIA_ABERTA", motivo=motivo, transacao=transacao)
        return "PENDENCIA"

    def entregar(self, compra: dict) -> str:
        """Entrega fictícia: na data prevista, o estoque de casa aumenta."""
        agora = self._servico.agora()
        estoque = self._repo.estoque(compra["mandateId"])
        comprimidos, _ = estoque_em_dias(estoque, agora)
        novo = comprimidos + compra["comprimidos"]
        if not self._repo.registrar_entrega(compra, estoque, novo, agora):
            return "AGUARDAR"
        self._evento(compra, "ENTREGUE", comprimidosEmCasa=novo)
        return "ENTREGUE"

    def _retomar(self, mandato: dict) -> str:
        # Inicia antes de apagar o agendamento: repetir um ciclo é seguro, perdê-lo não.
        self._iniciar_ciclo(mandato["mandateId"], mandato["proximaConsultaCiclo"])
        self._repo.concluir_consulta(mandato)
        return "CICLO_RETOMADO"

    def _evento(self, compra: dict, tipo: str, **dados) -> None:
        tarefa = f"{compra['mandateId']}#{compra['ciclo']}"
        self._repo.registrar_evento(tarefa, tipo, self._servico.agora(), **dados)
