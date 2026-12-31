"""Serviço de Mandatos com o Serviço de Compras real por trás e a testnet simulada."""

import json
from datetime import timedelta

import pytest
from ambiente import BETA_B, LAB_A, MANDATO, PRODUTO

from continuo.mandatos.handler import atender
from continuo.mandatos.servico import ServicoDeMandatos

PEDIDO = {
    "sku": LAB_A,
    "aceitaGenerico": True,
    "farmaciaIds": ["farmacia-alfa", "farmacia-beta"],
    "consumoDiario": 1,
    "comprimidosEmCasa": 12,
    "maxPorCompraCentavos": 4500,
    "maxTotalCentavos": 54000,
    "maxCompras": 12,
    "preferencia": "Prefiro o mesmo laboratório.",
}


class FuncoesFalsas:
    def __init__(self, servico):
        self._servico, self.iniciados = servico, []

    def executar_aprovacao(self, excecao_id):
        self.resultado = self._servico.executar_aprovacao(excecao_id)

    def consultar_compra(self, *chaves):
        return self._servico.consultar_compra(*chaves)

    def iniciar_agente(self, *dados):
        self.iniciados.append(dados)


class Api:
    """Chama as rotas como o API Gateway, com o login de uma pessoa."""

    def __init__(self, amb):
        self.amb = amb
        cliente = amb.db.meta.client
        for tabela in ("mandatos", "excecoes"):
            cliente.update_table(
                TableName=tabela,
                AttributeDefinitions=[{"AttributeName": "userId", "AttributeType": "S"}],
                GlobalSecondaryIndexUpdates=[
                    {
                        "Create": {
                            "IndexName": "porUsuario",
                            "KeySchema": [{"AttributeName": "userId", "KeyType": "HASH"}],
                            "Projection": {"ProjectionType": "ALL"},
                        }
                    }
                ],
            )
        amb.db.Table("mandatos").delete_item(Key={"mandateId": MANDATO})
        nomes = ("mandatos", "farmacias", "estoques", "compras", "excecoes")
        self.servico = ServicoDeMandatos(
            amb.repo,
            {n: amb.db.Table(n) for n in nomes},
            amb.chave["plataforma"],
            amb.chave["agente"],
            agora=amb.relogio,
        )
        self.funcoes = FuncoesFalsas(amb.servico)
        self.pedido = {**PEDIDO, "validoAte": f"{amb.relogio.agora + timedelta(days=300):%Y-%m-%d}"}
        self.login = {}
        self.entrar()
        amb.kms.assinaturas["plataforma"] = 0  # descarta as do mandato de exemplo

    def entrar(self, usuario="usr_001"):
        """Login com senha e código neste instante."""
        self.login[usuario] = int(self.amb.relogio.agora.timestamp())

    def __call__(self, rota, corpo=None, usuario="usr_001", grupo="paciente", **parametros):
        dados = {
            "sub": usuario,
            "auth_time": str(self.login.get(usuario, 0)),
            "cognito:groups": f"[{grupo}]",
        }
        evento = {
            "routeKey": rota,
            "pathParameters": parametros,
            "body": corpo if isinstance(corpo, str) else json.dumps(corpo or {}),
            "requestContext": {"authorizer": {"jwt": {"claims": dados}}},
        }
        resposta = atender(evento, self.servico, self.funcoes)
        return resposta["statusCode"], json.loads(resposta["body"])

    def rascunhar(self, **mudancas):
        self.amb.relogio.avancar(seconds=5)  # o login já aconteceu quando a tela abre
        return self("POST /mandatos", {**self.pedido, **mudancas})

    def assinar(self, rascunho, **opcoes):
        corpo = {"resumo": opcoes.pop("resumo", rascunho["resumo"])}
        return self("POST /mandatos/{mandateId}/assinatura", corpo, mandateId=rascunho["mandateId"], **opcoes)

    def criar(self):
        _, rascunho = self.rascunhar()
        self.amb.relogio.avancar(seconds=30)
        self.entrar()
        status, mandato = self.assinar(rascunho)
        assert status == 200, mandato
        return mandato["mandateId"]

    def comprar(self, mandate_id, opcao, ciclo="001"):
        from continuo.contratos import Sessao

        argumentos = {"opcaoId": opcao, "justificativa": "Atende ao prazo."}
        return self.amb.servico.executar("propor_compra", Sessao(mandate_id, ciclo), argumentos)


@pytest.fixture
def api(amb):
    return Api(amb)


# --- Assinatura ---


def test_mandato_assinado_e_aceito_pelo_servico_de_compras(api):
    mandate_id = api.criar()

    assert api.comprar(mandate_id, BETA_B)["situacao"] == "CONFIRMADA"


def test_login_antigo_nao_assina(api, amb):
    _, rascunho = api.rascunhar()
    amb.relogio.avancar(seconds=30)

    status, erro = api.assinar(rascunho)

    assert (status, erro["codigo"]) == (403, "CONFIRMAR_DE_NOVO")
    assert amb.kms.assinaturas["plataforma"] == 0


def test_so_assina_o_que_foi_mostrado(api, amb):
    _, rascunho = api.rascunhar()
    pedido = {**rascunho["pedido"], "maxPorCompraCentavos": 99_000}
    amb.mudar("mandatos", {"mandateId": rascunho["mandateId"]}, pedido=pedido)
    api.entrar()

    assert api.assinar(rascunho)[1]["codigo"] == "CONTEUDO_DIFERENTE"
    assert api.assinar(rascunho, resumo="outro")[1]["codigo"] == "CONTEUDO_DIFERENTE"
    assert amb.kms.assinaturas["plataforma"] == 0


def test_rascunho_vence(api, amb):
    _, rascunho = api.rascunhar()
    amb.relogio.avancar(minutes=16)
    api.entrar()

    assert api.assinar(rascunho)[1]["codigo"] == "RASCUNHO_VENCIDO"


def test_rascunho_nao_compra(api, amb):
    _, rascunho = api.rascunhar()

    assert api.comprar(rascunho["mandateId"], BETA_B)["situacao"] == "REJEITADA"
    assert amb.nada_foi_pago


def test_uma_autorizacao_ativa_por_vez(api):
    api.criar()
    _, outro = api.rascunhar()
    api.entrar()

    assert api.assinar(outro)[1]["codigo"] == "JA_EXISTE"


# --- Cada um vê e muda só o que é seu ---


def test_outra_pessoa_nao_ve_nem_muda(api):
    mandate_id = api.criar()
    api.entrar("usr_002")
    outra = {"usuario": "usr_002", "mandateId": mandate_id}

    assert api("POST /mandatos/{mandateId}/revogacao", **outra)[0] == 404
    assert api("POST /mandatos/{mandateId}/mensagens", **outra)[0] == 404
    assert api("GET /painel", usuario="usr_002")[1]["mandato"] is None


def test_operadora_nao_acessa_dados_de_paciente(api):
    assert api("GET /painel", grupo="operadora")[0] == 403


# --- Conferência do pedido ---


@pytest.mark.parametrize(
    "mudanca",
    [
        {"sku": "nao-existe"},
        {"farmaciaIds": []},
        {"farmaciaIds": ["farmacia-x"]},
        {"farmaciaIds": ["farmacia-alfa", "farmacia-alfa"]},
        {"consumoDiario": 0},
        {"consumoDiario": True},
        {"maxPorCompraCentavos": 45.5},
        {"maxTotalCentavos": 100},
        {"maxCompras": 13},
        {"validoAte": "2020-01-01"},
        {"validoAte": "amanhã"},
        {"aceitaGenerico": "sim"},
        {"aceitaGenerico": False},  # o escolhido é genérico
        {"preferencia": "x" * 301},
    ],
)
def test_pedido_invalido(api, mudanca):
    assert api.rascunhar(**mudanca)[0] == 400


def test_corpo_malformado(api):
    assert api("POST /mandatos", "{")[0] == 400
    assert api("POST /mandatos", "[]")[0] == 400


def test_retencao_de_receita_nunca_e_automatizada(api, amb):
    amb.gravar("produtos", {**PRODUTO, "sku": "controlado", "retencaoReceita": True})

    assert api.rascunhar(sku="controlado")[0] == 400
    assert "controlado" not in str(api.rascunhar()[1]["pedido"]["produtosAceitos"])


# --- Revogação ---


def test_revogar_bloqueia_a_proxima_compra_e_guarda_os_totais(api, amb):
    mandate_id = api.criar()
    api.comprar(mandate_id, BETA_B)

    status, mandato = api("POST /mandatos/{mandateId}/revogacao", mandateId=mandate_id)

    assert (status, mandato["situacao"]) == (200, "REVOGADO")
    assert (mandato["totalGastoCentavos"], mandato["quantidadeCompras"]) == (4300, 1)
    assert mandato["proximaConsultaEm"] is None
    assert api.comprar(mandate_id, BETA_B, "002")["motivo"] == "MANDATO_INATIVO"


# --- Compra acima do limite ---


def pendencia(api, amb):
    mandate_id = api.criar()
    amb.relogio.avancar(minutes=1)
    amb.encarecer()
    api.comprar(mandate_id, BETA_B)
    return mandate_id, api("GET /painel")[1]["pendencia"]


def test_aprovar_compra_acima_do_limite(api, amb):
    mandate_id, excecao = pendencia(api, amb)
    corpo = {"excecaoId": excecao["excecaoId"], "valorCentavos": excecao["valorCentavos"]}

    assert api("POST /excecoes/aprovacao", corpo)[1]["codigo"] == "FALTA_REVISAR"
    assert api("POST /excecoes/revisao", corpo)[0] == 200
    amb.relogio.avancar(seconds=20)
    assert api("POST /excecoes/aprovacao", corpo)[1]["codigo"] == "CONFIRMAR_DE_NOVO"
    assert amb.nada_foi_pago

    api.entrar()
    assert api("POST /excecoes/aprovacao", {**corpo, "valorCentavos": 1})[1]["codigo"] == "CONTEUDO_DIFERENTE"
    assert api("POST /excecoes/aprovacao", corpo)[0] == 202
    assert api.funcoes.resultado["situacao"] == "CONFIRMADA"
    assert api("POST /excecoes/aprovacao", corpo)[1]["codigo"] == "JA_PROCESSADO"
    assert len(amb.no.transferencias) == 1

    painel = api("GET /painel")[1]
    assert painel["pendencia"] is None
    assert painel["compras"][0]["valorCentavos"] == excecao["valorCentavos"]


def test_recusar_nao_paga(api, amb):
    _, excecao = pendencia(api, amb)

    assert api("POST /excecoes/recusa", {"excecaoId": excecao["excecaoId"]})[0] == 200
    assert api("GET /painel")[1]["pendencia"] is None
    assert amb.nada_foi_pago


def test_telas_nao_recebem_documentos_assinados(api, amb):
    pendencia(api, amb)

    texto = json.dumps(api("GET /painel")[1])

    for campo in ("checkoutJwt", "checkoutAberto", "pagamentoAberto", "paymentMandate"):
        assert campo not in texto


# --- Mensagem e dossiê ---


def test_mensagem_inicia_o_agente_no_ciclo_atual(api):
    mandate_id = api.criar()

    status, _ = api("POST /mandatos/{mandateId}/mensagens", {"mensagem": "Viajo sexta"}, mandateId=mandate_id)

    assert status == 202
    assert api.funcoes.iniciados == [(mandate_id, "001", "Viajo sexta")]


def test_dossie_da_compra(api):
    mandate_id = api.criar()
    api.comprar(mandate_id, BETA_B)
    rota = "GET /mandatos/{mandateId}/compras/{ciclo}"

    status, dossie = api(rota, mandateId=mandate_id, ciclo="001")

    assert (status, dossie["autorizado"]["assinaturasValidas"]) == (200, True)
    assert dossie["eventos"][0]["tipo"] == "MANDATO_ASSINADO"
    assert api(rota, mandateId=mandate_id, ciclo="002")[0] == 404


# --- Próximas consultas ---


def test_estoque_baixo_procura_ja_e_estoque_alto_espera(api, amb):
    mandate_id = api.criar()
    assert api("GET /painel")[1]["mandato"]["proximaConsultaEm"] <= f"{amb.relogio.agora:%Y-%m-%dT%H:%M:%SZ}"
    api("POST /mandatos/{mandateId}/revogacao", mandateId=mandate_id)

    api.pedido["comprimidosEmCasa"] = 30
    api.criar()

    esperado = amb.relogio.agora + timedelta(days=18)
    assert api("GET /painel")[1]["mandato"]["proximaConsultaEm"][:10] == f"{esperado:%Y-%m-%d}"


def test_depois_da_entrega_agenda_o_mes_seguinte(api, amb):
    mandate_id = api.criar()
    amb.reconciliador.executar()  # retoma o ciclo e apaga o agendamento
    api.comprar(mandate_id, BETA_B)
    assert api.servico.agendar_proximas() == []  # ainda não entregue

    amb.relogio.avancar(days=2)
    amb.reconciliador.executar()

    assert api.servico.agendar_proximas() == [mandate_id]
    mandato = api("GET /painel")[1]["mandato"]
    assert mandato["cicloAtual"] == "002"
    # 40 comprimidos em casa chegam a 12 em 28 dias, depois do intervalo mínimo de 25.
    assert mandato["proximaConsultaEm"][:10] == f"{amb.relogio.agora + timedelta(days=28):%Y-%m-%d}"
    assert api.servico.agendar_proximas() == []


def test_agente_que_nao_terminou_repete_o_mesmo_ciclo(api, amb):
    api.criar()
    amb.reconciliador.executar()

    api.servico.agendar_proximas()

    assert api("GET /painel")[1]["mandato"]["cicloAtual"] == "001"
    assert api("GET /painel")[1]["mandato"]["proximaConsultaEm"] is not None


def test_decisao_pendente_nao_reinicia_o_agente(api, amb):
    _, excecao = pendencia(api, amb)
    amb.reconciliador.executar()
    assert api.servico.agendar_proximas() == []

    api("POST /excecoes/recusa", {"excecaoId": excecao["excecaoId"]})

    assert len(api.servico.agendar_proximas()) == 1
    assert api("GET /painel")[1]["mandato"]["cicloAtual"] == "002"
