"""Serviço de Mandatos: o único que assina em nome da vontade do paciente.

Toda assinatura segue três passos: mostrar o conteúdo exato, exigir um login novo com
segundo fator depois disso e só então assinar o que foi mostrado.
"""

import json
import uuid
from datetime import datetime, timedelta
from hashlib import sha256

from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError

from continuo.compras.ap2 import aprovar_excecao, emitir_mandatos_abertos
from continuo.compras.modelos import Bloqueio, Situacao, agora_utc, para_data, para_texto
from continuo.compras.repositorio import _simples
from continuo.compras.servico import estoque_em_dias
from continuo.identidade import Usuario
from continuo.mandatos.pedido import conferir

VALIDADE_DO_RASCUNHO = timedelta(minutes=15)
VALIDADE_DA_APROVACAO = timedelta(minutes=10)
# Com menos dias de remédio do que isto, o agente começa a procurar.
ANTECEDENCIA_DIAS = 12
# Depois de uma recusa ou de um ciclo sem resultado.
NOVA_TENTATIVA = timedelta(days=1)
POR_USUARIO = "porUsuario"


class Recusado(Exception):
    """O pedido não pode ser atendido. `status` é o código HTTP."""

    def __init__(self, status: int, codigo: str, mensagem: str):
        super().__init__(codigo)
        self.status, self.codigo, self.mensagem = status, codigo, mensagem


def _nao_encontrado() -> Recusado:
    # A mesma resposta para o que não existe e para o que é de outra pessoa.
    return Recusado(404, "NAO_ENCONTRADO", "Não encontramos esse registro.")


def _resumo_criptografico(mandate_id: str, pedido: dict) -> str:
    texto = json.dumps({"mandateId": mandate_id, **pedido}, sort_keys=True, ensure_ascii=False)
    return sha256(texto.encode()).hexdigest()


def numero_do_ciclo(numero: int) -> str:
    return f"{numero:03d}"


class ServicoDeMandatos:
    def __init__(self, repo, tabelas: dict, plataforma, agente, agora=agora_utc):
        self.repo, self._t = repo, tabelas
        self._plataforma, self._agente = plataforma, agente
        self.agora = agora

    # --- Autorização ---

    def rascunhar(self, usuario: Usuario, dados: dict) -> dict:
        agora = self.agora()
        pedido = conferir(dados, self.repo.produtos(), self.farmacias(), agora)
        mandate_id = str(uuid.uuid4())
        resumo = _resumo_criptografico(mandate_id, pedido)
        self._t["mandatos"].put_item(
            Item={
                "mandateId": mandate_id,
                "userId": usuario.id,
                "situacao": "RASCUNHO",
                "criadoEm": para_texto(agora),
                "resumo": resumo,
                "pedido": pedido,
            }
        )
        return {"mandateId": mandate_id, "resumo": resumo, "pedido": pedido}

    def assinar(self, usuario: Usuario, mandate_id: str, resumo: str) -> dict:
        agora = self.agora()
        registro = self._meu_mandato(usuario, mandate_id)
        if registro["situacao"] != "RASCUNHO":
            raise Recusado(409, "JA_PROCESSADO", "Esta autorização já foi processada.")
        pedido, criado = registro["pedido"], para_data(registro["criadoEm"])
        if agora - criado > VALIDADE_DO_RASCUNHO:
            raise Recusado(409, "RASCUNHO_VENCIDO", "O tempo para confirmar acabou. Revise de novo.")
        # Refaz a conta sobre o que está gravado: é isso que será assinado.
        if resumo != registro["resumo"] or resumo != _resumo_criptografico(mandate_id, pedido):
            raise Recusado(409, "CONTEUDO_DIFERENTE", "O conteúdo mudou. Revise de novo.")
        self._exigir_confirmacao(usuario, criado, agora)
        if any(m["situacao"] == "ATIVO" for m in self._do_usuario("mandatos", usuario)):
            raise Recusado(409, "JA_EXISTE", "Desligue a autorização atual antes de criar outra.")

        documentos = emitir_mandatos_abertos(
            {
                "mandateId": mandate_id,
                "userId": usuario.id,
                **{
                    c: pedido[c]
                    for c in (
                        "principioAtivo", "dosagemMg", "forma", "quantidade",
                        "aceitaGenerico", "intervaloMinimoDias", "preferencia",
                    )
                },
            },
            {
                "produtos": [{"sku": p["sku"], "titulo": p["titulo"]} for p in pedido["produtosAceitos"]],
                "farmacias": [{"id": f["farmaciaId"], "nome": f["nome"]} for f in pedido["farmacias"]],
                **{c: pedido[c] for c in ("maxPorCompraCentavos", "maxTotalCentavos", "maxCompras")},
            },
            self._plataforma,
            self._agente,
            agora,
            para_data(pedido["validoAte"]),
        )
        estoque = {
            "mandateId": mandate_id,
            "comprimidos": pedido["comprimidosEmCasa"],
            "consumoDiario": pedido["consumoDiario"],
            "medidoEm": para_texto(agora),
        }
        self._t["estoques"].put_item(Item=estoque)
        ciclo = numero_do_ciclo(1)
        gravou = self._mudar(
            "mandatos",
            {"mandateId": mandate_id},
            Attr("situacao").eq("RASCUNHO"),
            situacao="ATIVO",
            assinadoEm=para_texto(agora),
            cicloAtual=ciclo,
            proximaConsultaCiclo=ciclo,
            proximaConsultaEm=para_texto(self._quando_procurar(estoque, None, 0, agora)),
            **documentos,
        )
        if not gravou:
            raise Recusado(409, "JA_PROCESSADO", "Esta autorização já foi processada.")
        self.repo.registrar_evento(f"{mandate_id}#{ciclo}", "MANDATO_ASSINADO", agora, resumo=resumo)
        return self.mandato(usuario, mandate_id)

    def revogar(self, usuario: Usuario, mandate_id: str) -> dict:
        """Não exige segundo fator: parar de gastar deve ser sempre fácil."""
        registro = self._meu_mandato(usuario, mandate_id)
        agora = self.agora()
        # Muda só estes campos. O total gasto e o número de compras continuam no item.
        self._t["mandatos"].update_item(
            Key={"mandateId": mandate_id},
            UpdateExpression="SET situacao = :r, revogadoEm = if_not_exists(revogadoEm, :agora)"
            " REMOVE proximaConsultaEm, proximaConsultaCiclo",
            ExpressionAttributeValues={":r": "REVOGADO", ":agora": para_texto(agora)},
        )
        if registro["situacao"] == "ATIVO":
            self.repo.registrar_evento(
                f"{mandate_id}#{registro['cicloAtual']}", "MANDATO_REVOGADO", agora
            )
        return self.mandato(usuario, mandate_id)

    # --- Compra acima do limite ---

    def revisar_excecao(self, usuario: Usuario, excecao_id: str) -> dict:
        """Marca o momento em que o valor exato foi mostrado. A confirmação tem de vir depois."""
        self._minha_excecao(usuario, excecao_id, "APROVACAO")
        if not self._mudar(
            "excecoes",
            {"excecaoId": excecao_id},
            Attr("situacao").eq("PENDENTE"),
            revisadaEm=para_texto(self.agora()),
        ):
            raise self._ja_decidida()
        return self._excecao_para_tela(self.repo.excecao(excecao_id))

    def aprovar(self, usuario: Usuario, excecao_id: str, valor: int) -> dict:
        """Assina só esta compra. Quem paga é o Serviço de Compras."""
        agora = self.agora()
        excecao = self._minha_excecao(usuario, excecao_id, "APROVACAO")
        if excecao["situacao"] != "PENDENTE":
            raise self._ja_decidida()
        if type(valor) is not int or valor != excecao["valorCentavos"]:
            raise Recusado(409, "CONTEUDO_DIFERENTE", "O valor mudou. Revise de novo.")
        if "revisadaEm" not in excecao:
            raise Recusado(409, "FALTA_REVISAR", "Revise a compra antes de confirmar.")
        self._exigir_confirmacao(usuario, para_data(excecao["revisadaEm"]), agora)
        if not self._mudar(
            "excecoes",
            {"excecaoId": excecao_id},
            Attr("situacao").eq("PENDENTE") & Attr("checkoutJwt").eq(excecao["checkoutJwt"]),
            situacao="APROVADA",
            decididaEm=para_texto(agora),
            **aprovar_excecao(excecao, self._plataforma, agora, agora + VALIDADE_DA_APROVACAO),
        ):
            raise self._ja_decidida()
        self._evento(excecao, "EXCECAO_APROVADA", agora, valorCentavos=valor)
        return {"excecaoId": excecao_id, "mandateId": excecao["mandateId"], "ciclo": excecao["ciclo"]}

    def recusar(self, usuario: Usuario, excecao_id: str) -> None:
        excecao, agora = self._minha_excecao(usuario, excecao_id), self.agora()
        if not self._mudar(
            "excecoes",
            {"excecaoId": excecao_id},
            Attr("situacao").eq("PENDENTE"),
            situacao="RECUSADA",
            decididaEm=para_texto(agora),
        ):
            raise self._ja_decidida()
        self._evento(excecao, "EXCECAO_RECUSADA", agora)

    # --- Consultas do paciente ---

    def catalogo(self) -> dict:
        return {
            "produtos": self.repo.produtos(),
            "farmacias": [{c: f[c] for c in ("farmaciaId", "nome")} for f in self.farmacias()],
        }

    def painel(self, usuario: Usuario) -> dict:
        """Tudo o que a tela inicial precisa, em uma chamada."""
        mandatos = [m for m in self._do_usuario("mandatos", usuario) if m["situacao"] != "RASCUNHO"]
        atual = max(
            mandatos, key=lambda m: (m["situacao"] == "ATIVO", m.get("assinadoEm", "")), default=None
        )
        ativo = atual is not None and atual["situacao"] == "ATIVO"
        pendentes = [
            e
            for e in self._do_usuario("excecoes", usuario)
            if e["situacao"] == "PENDENTE" and ativo and e["mandateId"] == atual["mandateId"]
        ]
        pendencia = max(pendentes, key=lambda e: e["criadaEm"], default=None)
        return {
            "mandato": atual and self._mandato_para_tela(atual),
            "estoque": atual and self._estoque_para_tela(atual),
            "pendencia": pendencia and self._excecao_para_tela(pendencia),
            "compras": self._compras(mandatos),
        }

    def mandato(self, usuario: Usuario, mandate_id: str) -> dict:
        return self._mandato_para_tela(self._meu_mandato(usuario, mandate_id))

    def ciclo_para_mensagem(self, usuario: Usuario, mandate_id: str) -> str:
        registro = self._meu_mandato(usuario, mandate_id)
        if registro["situacao"] != "ATIVO":
            raise Recusado(409, "MANDATO_INATIVO", "Esta autorização não está ativa.")
        return registro["cicloAtual"]

    def farmacias(self) -> list[dict]:
        return _simples(self._t["farmacias"].scan()["Items"])

    # --- Rotina: nenhum paciente pode ficar sem próxima consulta ---

    def agendar_proximas(self) -> list[str]:
        """Repetível. Cobre o mês seguinte e o ciclo em que o agente não terminou."""
        ativos = self._varrer(
            "mandatos", Attr("situacao").eq("ATIVO") & Attr("proximaConsultaEm").not_exists()
        )
        agendados = []
        for registro in ativos:
            # Os mandatos criados pelos scripts de teste não têm ciclo e não são acompanhados.
            if "cicloAtual" in registro and self._agendar(registro):
                agendados.append(registro["mandateId"])
        return agendados

    def _agendar(self, registro: dict) -> bool:
        agora, mandate_id, ciclo = self.agora(), registro["mandateId"], registro["cicloAtual"]
        pedido, compra = registro["pedido"], self.repo.compra(mandate_id, ciclo)
        proximo = numero_do_ciclo(int(ciclo) + 1)
        if compra and compra["situacao"] == Situacao.CONFIRMADA:
            if "entregueEm" not in compra:
                return False
            try:
                quando = self._quando_procurar(
                    self.repo.estoque(mandate_id),
                    para_data(registro["ultimaCompraEm"]),
                    pedido["intervaloMinimoDias"],
                    agora,
                )
            except Bloqueio:
                return False
        elif compra and compra["situacao"] != Situacao.LIBERADA:
            return False  # pagamento em andamento ou pendência: quem cuida é o Reconciliador
        else:
            excecoes = [
                e
                for e in self._excecoes_do_usuario(registro["userId"])
                if (e["mandateId"], e["ciclo"]) == (mandate_id, ciclo)
            ]
            if any(e["tipo"] == "NOVO_MANDATO" for e in excecoes):
                return False  # o limite acabou: só outra autorização resolve
            if any(self._em_decisao(e, agora) for e in excecoes):
                return False
            # Sem decisão do paciente, o mesmo ciclo é repetido, o que nunca paga duas vezes.
            proximo = proximo if excecoes else ciclo
            quando = agora + NOVA_TENTATIVA
        if quando >= para_data(pedido["validoAte"]):
            return False
        return self._mudar(
            "mandatos",
            {"mandateId": mandate_id},
            Attr("situacao").eq("ATIVO")
            & Attr("proximaConsultaEm").not_exists()
            & Attr("cicloAtual").eq(ciclo),
            cicloAtual=proximo,
            proximaConsultaCiclo=proximo,
            proximaConsultaEm=para_texto(quando),
        )

    @staticmethod
    def _em_decisao(excecao: dict, agora: datetime) -> bool:
        """Está com o paciente ou sendo executada. Uma aprovação antiga não resultou em compra."""
        if excecao["situacao"] == "APROVADA":
            return agora - para_data(excecao["decididaEm"]) < timedelta(hours=1)
        return excecao["situacao"] == "PENDENTE"

    @staticmethod
    def _quando_procurar(
        estoque: dict, ultima_compra: datetime | None, intervalo: int, agora: datetime
    ) -> datetime:
        """A data mais tardia entre o estoque baixo e o fim do intervalo mínimo."""
        _, dias = estoque_em_dias(estoque, agora)
        quando = agora + timedelta(days=max(dias - ANTECEDENCIA_DIAS, 0))
        return max(quando, ultima_compra + timedelta(days=intervalo)) if ultima_compra else quando

    # --- Apoio ---

    @staticmethod
    def _exigir_confirmacao(usuario: Usuario, mostrado_em: datetime, agora: datetime) -> None:
        if not usuario.confirmou_depois_de(mostrado_em, agora):
            raise Recusado(403, "CONFIRMAR_DE_NOVO", "Confirme com sua senha e o código do aplicativo.")

    @staticmethod
    def _ja_decidida() -> Recusado:
        return Recusado(409, "JA_PROCESSADO", "Esta decisão já foi tomada.")

    def _meu_mandato(self, usuario: Usuario, mandate_id: str) -> dict:
        registro = self.repo.mandato(mandate_id)
        if registro is None or registro.get("userId") != usuario.id:
            raise _nao_encontrado()
        return registro

    def _minha_excecao(self, usuario: Usuario, excecao_id: str, tipo: str | None = None) -> dict:
        excecao = self.repo.excecao(excecao_id)
        if excecao is None or excecao["userId"] != usuario.id:
            raise _nao_encontrado()
        if tipo and excecao["tipo"] != tipo:
            raise Recusado(409, "NAO_APROVAVEL", "Esta pendência não pode ser aprovada.")
        return excecao

    def _do_usuario(self, tabela: str, usuario: Usuario) -> list[dict]:
        return self._por_usuario(tabela, usuario.id)

    def _excecoes_do_usuario(self, user_id: str) -> list[dict]:
        return self._por_usuario("excecoes", user_id)

    def _por_usuario(self, tabela: str, user_id: str) -> list[dict]:
        consulta = {"IndexName": POR_USUARIO, "KeyConditionExpression": Key("userId").eq(user_id)}
        return self._paginar(self._t[tabela].query, consulta)

    def _varrer(self, tabela: str, filtro) -> list[dict]:
        return self._paginar(self._t[tabela].scan, {"FilterExpression": filtro})

    @staticmethod
    def _paginar(operacao, argumentos: dict) -> list[dict]:
        itens, extra = [], {}
        while True:
            pagina = operacao(**argumentos, **extra)
            itens += pagina["Items"]
            if "LastEvaluatedKey" not in pagina:
                return _simples(itens)
            extra = {"ExclusiveStartKey": pagina["LastEvaluatedKey"]}

    def _mudar(self, tabela: str, chave: dict, condicao, **campos) -> bool:
        """False quando a condição não vale mais e nada foi alterado."""
        try:
            self._t[tabela].update_item(
                Key=chave,
                UpdateExpression="SET " + ", ".join(f"#{c} = :{c}" for c in campos),
                ConditionExpression=condicao,
                ExpressionAttributeNames={f"#{c}": c for c in campos},
                ExpressionAttributeValues={f":{c}": v for c, v in campos.items()},
            )
            return True
        except ClientError as erro:
            if erro.response["Error"]["Code"] != "ConditionalCheckFailedException":
                raise
            return False

    def _evento(self, excecao: dict, tipo: str, em: datetime, **dados) -> None:
        tarefa = f"{excecao['mandateId']}#{excecao['ciclo']}"
        self.repo.registrar_evento(tarefa, tipo, em, excecaoId=excecao["excecaoId"], **dados)

    # --- Formato das telas: só o necessário, sem documentos assinados ---

    @staticmethod
    def _mandato_para_tela(registro: dict) -> dict:
        campos = ("mandateId", "situacao", "criadoEm", "assinadoEm", "revogadoEm", "proximaConsultaEm")
        return {
            **{c: registro.get(c) for c in campos},
            **registro["pedido"],
            "cicloAtual": registro.get("cicloAtual"),
            "totalGastoCentavos": registro.get("totalGastoCentavos", 0),
            "quantidadeCompras": registro.get("quantidadeCompras", 0),
        }

    def _estoque_para_tela(self, registro: dict) -> dict | None:
        estoque = self.repo.estoque(registro["mandateId"])
        try:
            comprimidos, dias = estoque_em_dias(estoque, self.agora())
        except Bloqueio:
            return None
        return {"comprimidos": comprimidos, "dias": dias, "consumoDiario": estoque["consumoDiario"]}

    @staticmethod
    def _excecao_para_tela(excecao: dict) -> dict:
        ocultos = {"checkoutJwt", "checkoutMandate", "paymentMandate", "userId"}
        return {c: v for c, v in excecao.items() if c not in ocultos}

    def _compras(self, mandatos: list[dict]) -> list[dict]:
        campos = (
            "mandateId", "ciclo", "situacao", "farmacia", "titulo", "laboratorio", "comprimidos",
            "precoCentavos", "freteCentavos", "valorCentavos", "codigo", "justificativa",
            "transacao", "reservadaEm", "entregaPrevista", "entregueEm",
        )
        itens = []
        for m in mandatos:
            consulta = {"KeyConditionExpression": Key("mandateId").eq(m["mandateId"])}
            itens += self._paginar(self._t["compras"].query, consulta)
        itens.sort(key=lambda c: c["reservadaEm"], reverse=True)
        return [{c: item.get(c) for c in campos} for item in itens]
