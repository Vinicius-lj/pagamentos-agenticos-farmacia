"""Fluxo da compra: verificar, reservar, fechar os mandatos, pagar e comprovar."""

import logging
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from continuo import contexto
from continuo.compras import ap2, regras
from continuo.compras.modelos import (
    ENCERRAM_O_CICLO,
    EXIGEM_NOVO_MANDATO,
    Bloqueio,
    Motivo,
    Situacao,
    agora_utc,
    inteiro,
    para_data,
    para_texto,
)
from continuo.compras.repositorio import CicloJaComprado, EstadoMudou, consumo_do
from continuo.contratos import Sessao, referencia_do_ciclo
from continuo.farmacias.cliente import PedidoIncerto
from continuo.rede import SemResposta

log = logging.getLogger(__name__)

EXPLORADOR = "https://sepolia.basescan.org/tx/"
VALIDADE_DOS_MANDATOS = timedelta(minutes=5)
_TENTATIVAS_DE_RESERVA = 3
_ESPERAS_PELA_CARTEIRA = (0, 1, 2, 2)
_ESPERAS_PELA_REDE = (2, 2, 2, 2)
ENVIADAS = [Situacao.PAGAMENTO_PENDENTE, Situacao.PAGAMENTO_INCERTO, Situacao.PENDENCIA]

_MOTIVOS_DE_NOVO_MANDATO = {
    Motivo.LIMITE_TOTAL_ATINGIDO: "O saldo da sua autorização não cobre uma nova compra.",
    Motivo.NUMERO_DE_COMPRAS_ATINGIDO: "Sua autorização já atingiu o número máximo de compras.",
}


@dataclass(frozen=True)
class Chaves:
    """`plataforma` só verifica. As outras são as que o Serviço de Compras usa para assinar."""

    plataforma: object
    agente: object
    farmacia: object


@dataclass(frozen=True)
class Opcao:
    farmacia: dict
    produto: dict
    oferta: regras.Oferta

    @property
    def id(self) -> str:
        return f"{self.farmacia['farmaciaId']}|{self.oferta.sku}"

    @property
    def titulo(self) -> str:
        return self.produto.get("titulo") or self.oferta.sku


def estoque_em_dias(registro: dict | None, agora: datetime) -> tuple[int, int]:
    """(comprimidos, dias) estimados agora, descontando o consumo desde a última medição."""
    try:
        consumo = inteiro(registro["consumoDiario"], 1)
        passados = max((agora - para_data(registro["medidoEm"])).days, 0)
        comprimidos = max(inteiro(registro["comprimidos"]) - passados * consumo, 0)
    except (KeyError, TypeError, ValueError) as erro:
        raise Bloqueio(Motivo.ESTOQUE_DESCONHECIDO) from erro
    return comprimidos, contexto.dias_de_estoque(comprimidos, consumo)


class ServicoDeCompras:
    """Implementa o contrato `continuo.contratos.ServicoDeCompras`."""

    def __init__(self, repo, lojas, rede, chaves, carteira, agora=agora_utc, dormir=time.sleep):
        self.repo = repo
        self.lojas = lojas
        self.rede = rede
        self.chaves = chaves
        self.carteira = carteira
        self.agora = agora
        self._dormir = dormir

    def executar(self, operacao: str, sessao: Sessao, argumentos: dict) -> dict:
        """Operações do agente. Só os argumentos previstos são lidos."""
        operacoes = {
            "consultar_contexto": lambda: self._consultar_contexto(sessao),
            "listar_opcoes": lambda: self._listar_opcoes(sessao),
            "propor_compra": lambda: self._propor_compra(
                sessao, argumentos.get("opcaoId"), argumentos.get("justificativa")
            ),
            "aguardar": lambda: self._aguardar(sessao, argumentos.get("dias"), argumentos.get("motivo")),
            "devolver_ao_usuario": lambda: self._devolver(sessao, argumentos.get("motivo")),
        }
        if operacao not in operacoes:
            raise ValueError("Operação desconhecida")
        if not all(isinstance(v, str) and v and "#" not in v for v in (sessao.mandateId, sessao.ciclo)):
            raise ValueError("Sessão inválida")  # '#' separa mandato e ciclo nas chaves
        existente = self._compra_ativa(sessao)
        if existente:
            return self._resumo(existente)
        try:
            return operacoes[operacao]()
        except Bloqueio as b:
            self._evento(sessao, "RECUSADA", operacao=operacao, motivo=b.motivo, detalhe=b.detalhe)
            # Se propor_compra passou do saldo, outra opção mais barata ainda pode caber.
            sem_saida = operacao != "propor_compra" or b.motivo in ENCERRAM_O_CICLO
            if b.motivo in EXIGEM_NOVO_MANDATO and sem_saida:
                return self._pedir_novo_mandato(sessao, b)
            return self._rejeitada(b)

    # --- Consultas e decisões sem compra ----------------------------------------

    def _consultar_contexto(self, sessao: Sessao) -> dict:
        _, mandato = self._mandato(sessao)
        _, dias = estoque_em_dias(self.repo.estoque(sessao.mandateId), self.agora())
        ultima = self.repo.ultima_confirmada(sessao.mandateId)
        return {
            "diasDeEstoque": dias,
            "ultimaCompra": ultima
            and {"laboratorio": ultima["laboratorio"], "totalCentavos": ultima["valorCentavos"]},
            "preferencia": mandato.preferencia,
        }

    def _listar_opcoes(self, sessao: Sessao) -> dict:
        registro, mandato = self._mandato(sessao)
        permitidas, acima = self._opcoes(registro, mandato)
        _, dias = estoque_em_dias(self.repo.estoque(sessao.mandateId), self.agora())
        ultima = self.repo.ultima_confirmada(sessao.mandateId)
        opcoes = [
            {
                "opcaoId": o.id,
                "laboratorio": o.produto["laboratorio"],
                "farmacia": o.farmacia["nome"],
                "totalCentavos": o.oferta.total,
                "prazoEntregaDias": o.oferta.prazo_dias,
                "chegaATempo": contexto.chega_a_tempo(o.oferta.prazo_dias, dias),
                "variacaoPercentual": contexto.variacao_percentual(
                    o.oferta.total, ultima and ultima["valorCentavos"]
                ),
            }
            for o in permitidas
        ]
        self._evento(sessao, "OFERTAS_CONSULTADAS", opcoes=opcoes, acimaDoLimite=[o.id for o in acima])
        if opcoes:
            return {"opcoes": opcoes} | contexto.aviso_de_preco_alto(opcoes, dias)
        return {"opcoes": [], "motivo": Motivo.ACIMA_DO_LIMITE if acima else Motivo.OFERTA_INDISPONIVEL}

    def _aguardar(self, sessao: Sessao, dias, motivo) -> dict:
        registro, mandato = self._mandato(sessao)
        permitidas, _ = self._opcoes(registro, mandato)
        _, estoque = estoque_em_dias(self.repo.estoque(sessao.mandateId), self.agora())
        prazos = [o.oferta.prazo_dias for o in permitidas]
        if type(dias) is not int or not contexto.pode_aguardar(dias, estoque, prazos):
            raise Bloqueio(Motivo.ESTOQUE_PODE_ACABAR)
        quando = self.agora() + timedelta(days=dias)
        if not self.repo.agendar_consulta(sessao.mandateId, sessao.ciclo, quando):
            raise Bloqueio(Motivo.MANDATO_INATIVO)
        self._evento(sessao, "AGUARDANDO", dias=dias, motivo=_texto(motivo))
        return {"situacao": "AGENDADA", "novaConsultaEm": para_texto(quando), "encerraCiclo": True}

    def _devolver(self, sessao: Sessao, motivo) -> dict:
        """Se só houver ofertas acima do limite, já deixa pronta a melhor para aprovação."""
        registro, mandato = self._mandato(sessao)
        permitidas, acima = self._opcoes(registro, mandato)
        if acima and not permitidas:
            _, dias = estoque_em_dias(self.repo.estoque(sessao.mandateId), self.agora())
            melhor = min(
                acima,
                key=lambda o: (
                    not contexto.chega_a_tempo(o.oferta.prazo_dias, dias),
                    o.oferta.total,
                    o.oferta.prazo_dias,
                ),
            )
            excecao_id = self._pedir_aprovacao(sessao, mandato, melhor, _texto(motivo))
        else:
            excecao_id = f"{self._tarefa(sessao)}#DECISAO"
            self._abrir_excecao(sessao, mandato, excecao_id, "DECISAO", motivo=_texto(motivo))
        self._evento(sessao, "DEVOLVIDA_AO_PACIENTE", excecaoId=excecao_id, motivo=_texto(motivo))
        return {"situacao": "AGUARDANDO_PACIENTE", "excecaoId": excecao_id, "encerraCiclo": True}

    def _pedir_novo_mandato(self, sessao: Sessao, b: Bloqueio) -> dict:
        """Nenhuma oferta cabe no que resta do mandato. O paciente precisa saber disso."""
        _, mandato = self._mandato(sessao)
        excecao_id = f"{self._tarefa(sessao)}#NOVO_MANDATO"
        self._abrir_excecao(
            sessao, mandato, excecao_id, "NOVO_MANDATO", motivo=_MOTIVOS_DE_NOVO_MANDATO[b.motivo]
        )
        return self._rejeitada(b) | {"excecaoId": excecao_id, "encerraCiclo": True}

    def _opcoes(self, registro: dict, mandato: regras.Mandato) -> tuple[list[Opcao], list[Opcao]]:
        """Ofertas equivalentes nas farmácias autorizadas: (dentro do limite, acima do limite)."""
        permitidas, acima, bloqueio = [], [], None
        for produto in self.repo.produtos():
            try:
                regras.verificar_produto(mandato, produto)
            except Bloqueio:
                continue
            for farmacia_id in mandato.farmacias:
                try:
                    farmacia = self._farmacia(mandato, farmacia_id)
                    oferta = self._oferta(farmacia, produto["sku"])
                except Bloqueio:
                    continue
                opcao = Opcao(farmacia, produto, oferta)
                try:
                    regras.verificar_consumo(mandato, consumo_do(registro), oferta.total, self.agora())
                except Bloqueio as b:
                    bloqueio = b
                    continue
                (permitidas if oferta.total <= mandato.max_por_compra else acima).append(opcao)
        if bloqueio and not permitidas and not acima:
            raise bloqueio
        return permitidas, acima

    # --- Compra -----------------------------------------------------------------

    def _propor_compra(self, sessao: Sessao, opcao_id, justificativa) -> dict:
        """Única porta de compra do agente. Não recebe preço, valor, destinatário nem mandato."""
        partes = opcao_id.split("|") if isinstance(opcao_id, str) else []
        if len(partes) != 2 or not all(partes):
            raise Bloqueio(Motivo.OPCAO_NAO_PERMITIDA)
        return self._comprar(sessao, partes[0], partes[1], _texto(justificativa))

    def executar_aprovacao(self, excecao_id: str) -> dict:
        """Chamada pelo Serviço de Mandatos depois que o paciente aprovou o valor exato com MFA."""
        excecao = self.repo.excecao(excecao_id)
        if excecao is None or excecao["tipo"] != "APROVACAO":
            return self._rejeitada(Bloqueio(Motivo.APROVACAO_INVALIDA))
        sessao = Sessao(excecao["mandateId"], excecao["ciclo"])
        existente = self._compra_ativa(sessao)
        if existente:
            return self._resumo(existente)
        try:
            if excecao["situacao"] != "APROVADA":
                raise Bloqueio(Motivo.APROVACAO_INVALIDA, excecao["situacao"])
            return self._comprar(
                sessao, excecao["farmaciaId"], excecao["sku"], "Aprovada pelo paciente", excecao
            )
        except Bloqueio as b:
            self._evento(sessao, "RECUSADA", operacao="executar_aprovacao", motivo=b.motivo, detalhe=b.detalhe)
            return self._rejeitada(b)

    def _comprar(self, sessao, farmacia_id, sku, justificativa, aprovacao=None) -> dict:
        registro, mandato = self._mandato(sessao)
        farmacia = self._farmacia(mandato, farmacia_id)
        produto = self.repo.produto(sku)
        if produto is None:
            raise Bloqueio(Motivo.OPCAO_NAO_PERMITIDA, "Produto desconhecido")
        regras.verificar_produto(mandato, produto)
        opcao = Opcao(farmacia, produto, self._oferta(farmacia, sku))
        # Limites do mandato antes do limite por compra: aprovar não resolveria estes.
        regras.verificar_consumo(mandato, consumo_do(registro), opcao.oferta.total, self.agora())
        try:
            regras.verificar_valor(mandato, opcao.oferta.total, aprovacao and aprovacao["valorCentavos"])
        except Bloqueio as b:
            if b.permite_aprovacao:
                excecao_id = self._pedir_aprovacao(sessao, mandato, opcao, justificativa)
                self._evento(sessao, "RECUSADA", operacao="propor_compra", motivo=b.motivo, detalhe=b.detalhe)
                return self._rejeitada(b) | {"excecaoId": excecao_id}
            raise
        item = self._item(sessao, opcao)
        if aprovacao:
            # Antes de reservar, para que uma aprovação falsa ou vencida não ocupe o ciclo.
            self._verificar_fechados(aprovacao, aprovacao["checkoutJwt"], item)
        try:
            compra, registro = self._reservar(sessao, mandato, opcao, justificativa, registro, aprovacao)
        except CicloJaComprado:
            return self._resumo(self.repo.compra(sessao.mandateId, sessao.ciclo))
        self._evento(sessao, "SALDO_RESERVADO", valorCentavos=item.total, opcaoId=opcao.id)

        dono = compra["tentativa"]
        try:
            return self._pagar(sessao, compra, opcao, item, registro, aprovacao)
        finally:
            self.repo.soltar_carteira(dono)

    def _reservar(self, sessao, mandato, opcao, justificativa, registro, aprovacao) -> tuple[dict, dict]:
        for _ in range(_TENTATIVAS_DE_RESERVA):
            agora = para_texto(self.agora())
            compra = {
                "mandateId": sessao.mandateId,
                "ciclo": sessao.ciclo,
                "userId": mandato.user_id,
                "tentativa": uuid.uuid4().hex,
                "situacao": Situacao.RESERVADA,
                "farmaciaId": opcao.farmacia["farmaciaId"],
                "farmacia": opcao.farmacia["nome"],
                "sku": opcao.oferta.sku,
                "titulo": opcao.titulo,
                "laboratorio": opcao.produto["laboratorio"],
                "comprimidos": mandato.quantidade,
                "ofertaId": opcao.oferta.oferta_id,
                "precoCentavos": opcao.oferta.preco,
                "freteCentavos": opcao.oferta.frete,
                "valorCentavos": opcao.oferta.total,
                "referencia": referencia_do_ciclo(sessao.mandateId, sessao.ciclo),
                "justificativa": justificativa,
                "excecaoId": aprovacao and aprovacao["excecaoId"],
                "reservadaEm": agora,
                "atualizadaEm": agora,
                "ultimaCompraAnterior": registro.get("ultimaCompraEm"),
            }
            try:
                self.repo.reservar(compra, registro, aprovacao)
                return compra, registro
            except EstadoMudou:
                # Outro ciclo gastou, ou o paciente revogou. Relê e aplica as mesmas regras de novo.
                registro, mandato = self._mandato(sessao)
                regras.verificar_consumo(
                    mandato, consumo_do(registro), opcao.oferta.total, self.agora()
                )
                if aprovacao and self.repo.excecao(aprovacao["excecaoId"])["situacao"] != "APROVADA":
                    raise Bloqueio(Motivo.APROVACAO_INVALIDA) from None
        raise Bloqueio(Motivo.CONFLITO, "Tente novamente")

    def _pagar(self, sessao, compra, opcao, item, registro, aprovacao) -> dict:
        # Até marcar_envio nada foi à rede: qualquer falha pode desfazer a reserva.
        try:
            self._criar_pedido(opcao, item)
            checkout_jwt, fechados = self._fechar(item, registro, aprovacao)
            self._esperar_carteira(compra["tentativa"])
            autorizacao = self.carteira.autorizar(
                item.referencia, opcao.farmacia["enderecoRecebimento"], item.total, self.agora()
            )
            bloco = self.rede.bloco_atual()
            transacao = self.carteira.preparar(autorizacao, self.rede)
            campos = {
                "autorizacao": autorizacao,
                "blocoInicial": bloco,
                "checkoutJwt": checkout_jwt,
                **fechados,
            }
            self.repo.marcar_envio(compra, self.agora(), **campos)
        except Exception as erro:
            if not isinstance(erro, (Bloqueio, EstadoMudou, PedidoIncerto, SemResposta)):
                log.error("falha antes do pagamento: %s", type(erro).__name__)
            return self._desfazer(sessao, compra, erro)

        compra = {**compra, **campos}
        self._evento(sessao, "PAGAMENTO_ENVIADO", valorUsdc=autorizacao["value"])
        try:
            self.rede.enviar(transacao)
        except Exception as erro:  # pode ter chegado à rede mesmo assim
            log.warning("envio sem resposta: %s", type(erro).__name__)
        for espera in _ESPERAS_PELA_REDE:
            self._dormir(espera)
            try:
                resultado, hash_transacao = self.rede.buscar_pagamento(autorizacao, bloco)
            except SemResposta:
                continue
            if resultado == "LIQUIDADO":
                return self._avisar_farmacia(sessao, compra, opcao.farmacia, hash_transacao)
        return self._incerta(sessao, compra, "NAO_CONFIRMADO_NA_REDE")

    def _criar_pedido(self, opcao: Opcao, item: ap2.Item) -> None:
        status, pedido = self.lojas.pedidos(opcao.farmacia).criar(item.referencia, opcao.oferta.oferta_id)
        esperado = {
            "referencia": item.referencia,
            "ofertaId": opcao.oferta.oferta_id,
            "sku": item.sku,
            "totalCentavos": item.total,
            "situacao": "AGUARDANDO_PAGAMENTO",
        }
        diferencas = [campo for campo, valor in esperado.items() if pedido.get(campo) != valor]
        if status not in (200, 201) or diferencas:
            raise Bloqueio(Motivo.PEDIDO_DIVERGENTE, f"HTTP {status}: {', '.join(diferencas)}")

    def _fechar(self, item: ap2.Item, registro: dict, aprovacao: dict | None) -> tuple[str, dict]:
        if aprovacao:
            checkout_jwt = aprovacao["checkoutJwt"]
            fechados = {c: aprovacao[c] for c in ("checkoutMandate", "paymentMandate")}
            self._verificar_fechados(fechados, checkout_jwt, item)
            return checkout_jwt, fechados
        agora = self.agora()
        checkout_jwt = ap2.assinar_checkout(item, self.chaves.farmacia)
        fechados = ap2.fechar_mandatos(
            registro, checkout_jwt, self.chaves.agente, agora, agora + VALIDADE_DOS_MANDATOS
        )
        consumo = consumo_do(registro)
        self._verificar_fechados(
            fechados, checkout_jwt, item, abertos=registro, gasto=consumo.total, usos=consumo.compras
        )
        return checkout_jwt, fechados

    def _verificar_fechados(self, fechados: dict, checkout_jwt: str, item: ap2.Item, **contexto_ap2) -> None:
        ap2.verificar_fechados(
            fechados,
            checkout_jwt,
            item,
            self.chaves.plataforma,
            self.chaves.farmacia,
            self.agora(),
            **contexto_ap2,
        )

    def _esperar_carteira(self, dono: str) -> None:
        for espera in _ESPERAS_PELA_CARTEIRA:
            self._dormir(espera)
            if self.repo.travar_carteira(dono, self.agora()):
                return
        raise Bloqueio(Motivo.CONFLITO, "Carteira ocupada")

    def _avisar_farmacia(self, sessao, compra, farmacia, transacao) -> dict:
        try:
            status, pedido = self.lojas.pedidos(farmacia).informar_pagamento(
                compra["referencia"], compra["ofertaId"], transacao
            )
        except PedidoIncerto:
            return self._incerta(sessao, compra, "FARMACIA_SEM_RESPOSTA", transacao=transacao)
        if status == 200 and self.pedido_confere(compra, pedido, transacao):
            return self.confirmar(compra, pedido, transacao)
        return self._incerta(sessao, compra, f"FARMACIA_RECUSOU:{status}", transacao=transacao)

    @staticmethod
    def pedido_confere(compra: dict, pedido: dict, transacao: str) -> bool:
        return (
            pedido.get("situacao") == "CONFIRMADO"
            and pedido.get("referencia") == compra["referencia"]
            and pedido.get("ofertaId") == compra["ofertaId"]
            and pedido.get("totalCentavos") == compra["valorCentavos"]
            and str(pedido.get("transacao")).lower() == transacao.lower()
            and isinstance(pedido.get("codigo"), str)
        )

    def confirmar(self, compra: dict, pedido: dict, transacao: str) -> dict:
        """Conclui a compra. Também usada pelo Reconciliador."""
        campos = {
            "codigo": pedido["codigo"],
            "entregaPrevista": pedido.get("entregaPrevista"),
            "transacao": transacao,
            "motivo": None,
            "recibos": ap2.emitir_recibos(
                compra,
                compra["referencia"],
                compra["farmaciaId"],
                self.chaves.farmacia,
                self.agora(),
                transacao=transacao,
                codigo=pedido["codigo"],
            ),
        }
        sessao = Sessao(compra["mandateId"], compra["ciclo"])
        try:
            self.repo.transicionar(compra, ENVIADAS, Situacao.CONFIRMADA, self.agora(), **campos)
        except EstadoMudou:
            pass  # outra execução já concluiu
        else:
            self._evento(sessao, "COMPRA_CONFIRMADA", transacao=transacao, codigo=pedido["codigo"])
        return self._resumo(self.repo.compra(compra["mandateId"], compra["ciclo"]))

    # --- Contestação --------------------------------------------------------------

    def consultar_compra(self, user_id: str, mandate_id: str, ciclo: str) -> dict | None:
        """Dossiê: o que foi autorizado, decidido, pago e entregue, e onde falhou."""
        compra = self.repo.compra(mandate_id, ciclo)
        if compra is None or compra["userId"] != user_id:
            return None
        registro = self.repo.mandato(mandate_id)
        try:
            ap2.verificar_abertos(registro, self.chaves.plataforma)
            valido = True
        except Bloqueio:
            valido = False
        recibos = compra.get("recibos") or {}
        transacao = compra.get("transacao")
        return {
            **self._resumo(compra),
            "autorizado": {
                "assinaturasValidas": valido,
                **{c: registro.get(c) for c in ("checkoutAberto", "pagamentoAberto", "regras")},
                "excecaoId": compra.get("excecaoId"),
            },
            "decisao": {"justificativa": compra["justificativa"]},
            "pago": {
                "checkoutMandate": compra.get("checkoutMandate"),
                "paymentMandate": compra.get("paymentMandate"),
                "recibo": recibos.get("pagamento"),
                "transacao": transacao,
                "explorador": EXPLORADOR + transacao if transacao else None,
            },
            "entregue": {
                "codigo": compra.get("codigo"),
                "recibo": recibos.get("checkout"),
                "entregaPrevista": compra.get("entregaPrevista"),
                "entregueEm": compra.get("entregueEm"),
            },
            "recibosValidos": bool(recibos)
            and all(ap2.assinatura_valida(r, self.chaves.farmacia) for r in recibos.values()),
            "eventos": self.repo.eventos(f"{mandate_id}#{ciclo}"),
        }

    # --- Apoio --------------------------------------------------------------------

    def _mandato(self, sessao: Sessao) -> tuple[dict, regras.Mandato]:
        """As regras saem dos documentos assinados, nunca de outros campos da tabela."""
        registro = self.repo.mandato(sessao.mandateId)
        if registro is None:
            raise Bloqueio(Motivo.MANDATO_INEXISTENTE)
        mandato = regras.ler_mandato(*ap2.verificar_abertos(registro, self.chaves.plataforma))
        regras.verificar_vigencia(mandato, registro["situacao"], self.agora())
        return registro, mandato

    def _farmacia(self, mandato: regras.Mandato, farmacia_id: str) -> dict:
        regras.verificar_farmacia(mandato, farmacia_id)
        farmacia = self.repo.farmacia(farmacia_id)
        if farmacia is None or not all(farmacia.get(c) for c in ("nome", "urlBase", "enderecoRecebimento")):
            raise Bloqueio(Motivo.FARMACIA_NAO_AUTORIZADA, "Farmácia sem cadastro completo")
        return farmacia

    def _oferta(self, farmacia: dict, sku: str) -> regras.Oferta:
        return regras.ler_oferta(self.lojas.oferta(farmacia, sku), sku, self.agora())

    def _item(self, sessao: Sessao, opcao: Opcao) -> ap2.Item:
        return ap2.Item(
            referencia=referencia_do_ciclo(sessao.mandateId, sessao.ciclo),
            farmacia_id=opcao.farmacia["farmaciaId"],
            farmacia_nome=opcao.farmacia["nome"],
            sku=opcao.oferta.sku,
            titulo=opcao.titulo,
            preco=opcao.oferta.preco,
            frete=opcao.oferta.frete,
        )

    def _pedir_aprovacao(self, sessao, mandato, opcao: Opcao, motivo: str) -> str:
        """O paciente aprova este checkout assinado, com produto, farmácia e valor exatos."""
        excecao_id = f"{self._tarefa(sessao)}#{opcao.id}#{opcao.oferta.total}"
        self._abrir_excecao(
            sessao,
            mandato,
            excecao_id,
            "APROVACAO",
            motivo=motivo,
            farmaciaId=opcao.farmacia["farmaciaId"],
            farmacia=opcao.farmacia["nome"],
            sku=opcao.oferta.sku,
            titulo=opcao.titulo,
            quantidade=mandato.quantidade,
            precoCentavos=opcao.oferta.preco,
            freteCentavos=opcao.oferta.frete,
            valorCentavos=opcao.oferta.total,
            limitePorCompraCentavos=mandato.max_por_compra,
            prazoEntregaDias=opcao.oferta.prazo_dias,
            checkoutJwt=ap2.assinar_checkout(self._item(sessao, opcao), self.chaves.farmacia),
        )
        return excecao_id

    def _abrir_excecao(self, sessao, mandato, excecao_id: str, tipo: str, **campos) -> None:
        self.repo.registrar_excecao(
            {
                "excecaoId": excecao_id,
                "tipo": tipo,
                "situacao": "PENDENTE",
                "mandateId": sessao.mandateId,
                "ciclo": sessao.ciclo,
                "userId": mandato.user_id,
                "criadaEm": para_texto(self.agora()),
                **campos,
            }
        )

    def _desfazer(self, sessao, compra, erro: Exception) -> dict:
        motivo = erro.motivo if isinstance(erro, Bloqueio) else type(erro).__name__
        try:
            self.repo.liberar(compra, [Situacao.RESERVADA], self.agora(), motivo)
            self._evento(sessao, "RESERVA_LIBERADA", motivo=motivo, detalhe=getattr(erro, "detalhe", ""))
        except Exception as falha:
            # Se não deu para desfazer agora, o Reconciliador resolve depois.
            log.error("reserva não liberada: %s", type(falha).__name__)
            return self._resumo(self.repo.compra(compra["mandateId"], compra["ciclo"]))
        if isinstance(erro, Bloqueio):
            return self._rejeitada(erro)
        return self._rejeitada(Bloqueio(Motivo.FALHA_ANTES_DO_PAGAMENTO, motivo))

    def _incerta(self, sessao, compra, motivo: str, **campos) -> dict:
        try:
            self.repo.transicionar(
                compra,
                [Situacao.PAGAMENTO_PENDENTE],
                Situacao.PAGAMENTO_INCERTO,
                self.agora(),
                motivo=motivo,
                **campos,
            )
            self._evento(sessao, "PAGAMENTO_INCERTO", motivo=motivo)
        except EstadoMudou:
            pass  # o Reconciliador chegou antes
        return self._resumo(self.repo.compra(compra["mandateId"], compra["ciclo"]))

    def _compra_ativa(self, sessao: Sessao) -> dict | None:
        compra = self.repo.compra(sessao.mandateId, sessao.ciclo)
        return compra if compra and compra["situacao"] != Situacao.LIBERADA else None

    @staticmethod
    def _tarefa(sessao: Sessao) -> str:
        return f"{sessao.mandateId}#{sessao.ciclo}"

    def _evento(self, sessao: Sessao, tipo: str, **dados) -> None:
        self.repo.registrar_evento(self._tarefa(sessao), tipo, self.agora(), **dados)

    @staticmethod
    def _rejeitada(b: Bloqueio) -> dict:
        resposta = {"situacao": "REJEITADA", "motivo": b.motivo}
        return resposta | {"encerraCiclo": True} if b.motivo in ENCERRAM_O_CICLO else resposta

    @staticmethod
    def _resumo(compra: dict) -> dict:
        """Já existe compra neste ciclo: o agente não tem mais nada a fazer."""
        campos = (
            "mandateId", "ciclo", "situacao", "motivo", "farmacia", "laboratorio", "sku",
            "titulo", "precoCentavos", "freteCentavos", "valorCentavos", "codigo",
            "entregaPrevista", "transacao", "reservadaEm", "atualizadaEm",
        )
        resumo = {campo: compra.get(campo) for campo in campos}
        return resumo | {"quantidade": compra.get("comprimidos"), "encerraCiclo": True}


def _texto(valor) -> str:
    return valor[:500] if isinstance(valor, str) else ""
