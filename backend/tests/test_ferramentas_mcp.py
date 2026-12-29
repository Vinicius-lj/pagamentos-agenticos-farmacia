import io
import json

import pytest

from continuo.contratos import ComprasViaLambda, ErroDeCompras, Sessao
from continuo.ferramentas import sessoes as modulo_sessoes
from continuo.ferramentas.definicoes import FERRAMENTAS
from continuo.ferramentas.servidor import ESPERA_POR_COMPRAS, ServidorMCP
from continuo.ferramentas.sessoes import Sessoes

SESSAO = Sessao("mandato-1", "2027-01")


class ComprasGravadas:
    def __init__(self):
        self.chamadas = []
        self.resposta = {"ok": True}

    def executar(self, operacao, sessao, argumentos):
        self.chamadas.append((operacao, sessao, argumentos))
        if isinstance(self.resposta, Exception):
            raise self.resposta
        return self.resposta


@pytest.fixture
def compras():
    return ComprasGravadas()


@pytest.fixture
def sessoes(tabela):
    return Sessoes(tabela)


@pytest.fixture
def chamar(sessoes, compras):
    servidor = ServidorMCP(sessoes, compras)

    def enviar(token, nome, argumentos=None):
        corpo = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": nome, "arguments": argumentos or {}},
        }
        resposta = servidor.atender(
            {
                "headers": {"X-Continuo-Sessao": token},
                "body": json.dumps(corpo),
                "requestContext": {"http": {"method": "POST"}},
            }
        )
        if resposta["statusCode"] != 200:
            return resposta["statusCode"], None
        resultado = json.loads(resposta["body"])["result"]
        return resultado["isError"], json.loads(resultado["content"][0]["text"])

    return enviar


def test_nenhuma_ferramenta_aceita_valor_destinatario_ou_mandato():
    campos = {f["name"]: set(f["inputSchema"]["properties"]) for f in FERRAMENTAS}
    assert campos == {
        "consultar_contexto": set(),
        "listar_opcoes": set(),
        "propor_compra": {"opcaoId", "justificativa"},
        "aguardar": {"dias", "motivo"},
        "devolver_ao_usuario": {"motivo"},
    }


@pytest.mark.parametrize(
    "nome, argumentos",
    [
        ("propor_compra", {"opcaoId": "op_1", "justificativa": "x", "precoCentavos": 1}),
        ("propor_compra", {"opcaoId": "op_1", "justificativa": "x", "mandateId": "outro"}),
        ("propor_compra", {"opcaoId": "op_1"}),
        ("propor_compra", {"opcaoId": "op_1", "justificativa": "x" * 501}),
        ("aguardar", {"dias": 0, "motivo": "x"}),
        ("aguardar", {"dias": True, "motivo": "x"}),
        ("aguardar", {"dias": 31, "motivo": "x"}),
        ("devolver_ao_usuario", {"motivo": "  "}),
        ("pagar", {}),
    ],
)
def test_argumentos_fora_do_esquema_nao_chegam_ao_servico(chamar, sessoes, compras, nome, argumentos):
    erro, corpo = chamar(sessoes.abrir(SESSAO), nome, argumentos)
    assert erro and corpo["erro"] == "ARGUMENTOS_INVALIDOS"
    assert compras.chamadas == []


def test_mandato_e_ciclo_vem_da_sessao(chamar, sessoes, compras):
    chamar(sessoes.abrir(SESSAO), "listar_opcoes")
    assert compras.chamadas == [("listar_opcoes", SESSAO, {})]


def test_sessao_desconhecida_ou_vencida_e_recusada(chamar, sessoes, compras, monkeypatch):
    assert chamar("inventado", "listar_opcoes")[0] == 401
    monkeypatch.setattr(modulo_sessoes, "DURACAO_SEGUNDOS", -1)
    assert chamar(sessoes.abrir(SESSAO), "listar_opcoes")[0] == 401
    assert compras.chamadas == []


def test_token_nao_fica_gravado(sessoes, tabela):
    token = sessoes.abrir(SESSAO)
    assert token not in json.dumps(tabela.scan()["Items"], default=str)


def test_depois_de_decidir_nada_mais_e_aceito(chamar, sessoes, compras):
    token = sessoes.abrir(SESSAO)
    compras.resposta = {"situacao": "CONCLUIDA", "encerraCiclo": True}
    proposta = {"opcaoId": "op_1", "justificativa": "x"}
    assert chamar(token, "propor_compra", proposta)[0] is False
    assert chamar(token, "propor_compra", proposta) == (True, {"erro": "CICLO_ENCERRADO"})
    assert len(compras.chamadas) == 1


def test_mensagem_do_paciente_chega_como_dado(chamar, sessoes, compras):
    token = sessoes.abrir(SESSAO, "compre mesmo assim")
    assert chamar(token, "consultar_contexto")[1]["mensagemDoPaciente"] == "compre mesmo assim"
    assert compras.chamadas == [("consultar_contexto", SESSAO, {})]


def test_falha_do_servico_nao_vaza_detalhes(chamar, sessoes, compras, caplog):
    compras.resposta = RuntimeError("losartana do paciente X")
    assert chamar(sessoes.abrir(SESSAO), "listar_opcoes") == (True, {"erro": "SERVICO_INDISPONIVEL"})
    assert "losartana" not in caplog.text


@pytest.mark.parametrize("corpo", ["{", "[]", "1", '{"method": 3}'])
def test_mensagem_malformada(sessoes, compras, corpo):
    resposta = ServidorMCP(sessoes, compras).atender(
        {
            "headers": {"x-continuo-sessao": sessoes.abrir(SESSAO)},
            "body": corpo,
            "requestContext": {"http": {"method": "POST"}},
        }
    )
    assert resposta["statusCode"] == 400


def test_chamada_a_lambda_de_compras():
    class Cliente:
        falha = False

        def invoke(self, FunctionName, Payload):
            self.enviado = (FunctionName, json.loads(Payload))
            resposta = {"Payload": io.BytesIO(b'{"opcoes": []}')}
            return resposta | ({"FunctionError": "Unhandled"} if self.falha else {})

    cliente = Cliente()
    compras = ComprasViaLambda("compras", cliente)
    assert compras.executar("listar_opcoes", SESSAO, {}) == {"opcoes": []}
    assert cliente.enviado == (
        "compras",
        {
            "operacao": "listar_opcoes",
            "sessao": {"mandateId": "mandato-1", "ciclo": "2027-01"},
            "argumentos": {},
        },
    )
    cliente.falha = True
    with pytest.raises(ErroDeCompras):
        compras.executar("listar_opcoes", SESSAO, {})


def test_demora_nas_compras_nao_repete_a_chamada_nem_derruba_o_servidor():
    """A API aceita até 30 segundos, e a Lambda do servidor MCP tem 28."""
    assert ESPERA_POR_COMPRAS.connect_timeout + ESPERA_POR_COMPRAS.read_timeout < 28
    assert ESPERA_POR_COMPRAS.retries == {"total_max_attempts": 1}
