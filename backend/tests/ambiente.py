"""Ambiente dos testes do Serviço de Compras.

São reais: as farmácias da frente 3, a busca na rede, o SDK do AP2 e as regras.
São simulados: DynamoDB (moto), KMS e o nó da testnet. O nó decodifica a transação com a
`eth-account`, que é independente do código testado, e imita o contrato do USDC.
O KMS é próprio porque o `moto` aplica o hash duas vezes em MessageType=DIGEST.
"""

import json
from datetime import datetime, timedelta, timezone

import boto3
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from eth_abi import decode
from eth_account import Account
from eth_account.messages import encode_typed_data
from eth_account.typed_transactions import TypedTransaction
from eth_utils import keccak
from hexbytes import HexBytes

from continuo import rede as rede_base
from continuo.compras.ap2 import ChaveKms, aprovar_excecao, emitir_mandatos_abertos
from continuo.compras.modelos import para_texto
from continuo.compras.pagamento import Carteira, RedeDePagamento
from continuo.compras.reconciliacao import Reconciliador
from continuo.compras.repositorio import Repositorio
from continuo.compras.servico import Chaves, ServicoDeCompras
from continuo.contratos import USDC, Sessao
from continuo.farmacias.api import atender
from continuo.farmacias.cliente import PedidoIncerto, validar_oferta
from continuo.farmacias.loja import Loja
from continuo.farmacias.repositorio import Repositorio as RepositorioDaLoja
from continuo.rede import SemResposta

MANDATO = "7f0c6c1e-5b0e-4d53-9a43-0d6f3f1f9a11"
CICLO = "2027-01"
LAB_A, LAB_B = "losartana-50mg-30cp-lab-a", "losartana-50mg-30cp-lab-b"
ALFA_A, BETA_B = f"farmacia-alfa|{LAB_A}", f"farmacia-beta|{LAB_B}"  # R$ 38, 5 dias e R$ 43, 1 dia
SEGUNDOS_POR_BLOCO = 2
METADE_DA_CURVA = 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0

REGRAS = {
    "mandateId": MANDATO,
    "userId": "usr_001",
    "principioAtivo": "losartana potassica",
    "dosagemMg": 50,
    "forma": "comprimido",
    "quantidade": 30,
    "aceitaGenerico": True,
    "intervaloMinimoDias": 25,
    "preferencia": "Prefiro o mesmo laboratório, mas troco se a diferença for grande.",
}
LIMITES = {
    "produtos": [{"sku": LAB_A, "titulo": "Losartana 50 mg"}, {"sku": LAB_B, "titulo": "Losartana 50 mg"}],
    "farmacias": [
        {"id": "farmacia-alfa", "nome": "Farmácia Alfa"},
        {"id": "farmacia-beta", "nome": "Farmácia Beta"},
    ],
    "maxPorCompraCentavos": 4500,
    "maxTotalCentavos": 54000,
    "maxCompras": 12,
}
PRODUTO = {
    "sku": LAB_A,
    "titulo": "Losartana 50 mg",
    "principioAtivo": "Losartana Potássica",
    "dosagemMg": 50,
    "forma": "comprimido",
    "quantidade": 30,
    "generico": True,
    "retencaoReceita": False,
    "laboratorio": "Laboratório A",
}


class KmsLocal:
    """Mesmo contrato do KMS real para SIGN_VERIFY com MessageType=DIGEST."""

    def __init__(self):
        self._chaves = {
            nome: ec.generate_private_key(ec.SECP256K1() if nome == "carteira" else ec.SECP256R1())
            for nome in ("plataforma", "agente", "farmacia", "carteira", "intrusa")
        }
        self.assinaturas = dict.fromkeys(self._chaves, 0)

    def sign(self, KeyId, Message, MessageType, SigningAlgorithm):
        assert (MessageType, SigningAlgorithm, len(Message)) == ("DIGEST", "ECDSA_SHA_256", 32)
        self.assinaturas[KeyId] += 1
        algoritmo = ec.ECDSA(utils.Prehashed(hashes.SHA256()))
        return {"Signature": self._chaves[KeyId].sign(Message, algoritmo)}

    def get_public_key(self, KeyId):
        formato = serialization.PublicFormat.SubjectPublicKeyInfo
        publica = self._chaves[KeyId].public_key()
        return {"PublicKey": publica.public_bytes(serialization.Encoding.DER, formato)}


class Relogio:
    def __init__(self):
        # O SDK carimba os mandatos com o horário real, então o teste parte dele.
        self.agora = datetime.now(timezone.utc).replace(microsecond=0)

    def __call__(self):
        self.agora += timedelta(milliseconds=1)
        return self.agora

    def avancar(self, **tempo):
        self.agora += timedelta(**tempo)

    def dormir(self, segundos):
        self.avancar(seconds=segundos)


def recuperar_pagador(autorizacao: dict, assinatura: bytes) -> str:
    campos = {"from": "address", "to": "address", "value": "uint256",
              "validAfter": "uint256", "validBefore": "uint256", "nonce": "bytes32"}
    mensagem = encode_typed_data(
        domain_data={"name": "USDC", "version": "2", "chainId": 84532, "verifyingContract": USDC},
        message_types={"TransferWithAuthorization": [{"name": n, "type": t} for n, t in campos.items()]},
        message_data=autorizacao,
    )
    return Account.recover_message(mensagem, signature=assinatura)


class NoFalso:
    """Nó JSON-RPC da testnet. `falha` simula onde a conversa se perde."""

    SELETOR = keccak(
        text="transferWithAuthorization(address,address,uint256,uint256,uint256,bytes32,uint8,bytes32,bytes32)"
    )[:4]

    def __init__(self, relogio):
        self._relogio = relogio
        self._inicio = int(relogio.agora.timestamp()) - 1000
        self.transferencias = {}  # nonce -> dados
        self.posicoes = []
        self.falha = None

    def bloco(self):
        return (int(self._relogio.agora.timestamp()) - self._inicio) // SEGUNDOS_POR_BLOCO

    def responder(self, metodo, *p):
        if self.falha == "fora_do_ar":
            raise SemResposta(metodo)
        resultado = getattr(self, metodo)(*p)
        if resultado is None:
            raise SemResposta(metodo)
        return resultado

    def eth_blockNumber(self):
        return hex(self.bloco())

    def eth_getBlockByNumber(self, numero, _):
        n = self.bloco() if numero == "latest" else int(numero, 16)
        if n > self.bloco():
            return None
        return {"number": hex(n), "timestamp": hex(self._inicio + n * SEGUNDOS_POR_BLOCO), "baseFeePerGas": "0xf4240"}

    def eth_getTransactionCount(self, _endereco, _bloco):
        return hex(len(self.posicoes))

    def _executar(self, remetente, dados: bytes):
        """As conferências do contrato do USDC para `transferWithAuthorization`."""
        assert dados[:4] == self.SELETOR
        de, para, valor, depois, antes, nonce, v, r, s = decode(
            ["address", "address", "uint256", "uint256", "uint256", "bytes32", "uint8", "bytes32", "bytes32"],
            dados[4:],
        )
        autorizacao = {"from": de, "to": para, "value": valor, "validAfter": depois,
                       "validBefore": antes, "nonce": nonce}
        horario = int(self._relogio.agora.timestamp())
        if not depois < horario < antes or nonce.hex() in self.transferencias or self.falha == "sem_saldo":
            return None
        assert int.from_bytes(s, "big") <= METADE_DA_CURVA, "o contrato recusa a metade alta de s"
        assert recuperar_pagador(autorizacao, r + s + bytes([v])).lower() == de == remetente.lower()
        return autorizacao

    def eth_estimateGas(self, chamada):
        assert chamada["to"] == USDC
        return self._executar(chamada["from"], bytes.fromhex(chamada["data"][2:])) and hex(90_000)

    def eth_sendRawTransaction(self, bruta):
        if self.falha == "envio_perdido":
            raise SemResposta("eth_sendRawTransaction")
        campos = TypedTransaction.from_bytes(HexBytes(bruta)).as_dict()
        remetente = Account.recover_transaction(bruta)
        assert campos["s"] <= METADE_DA_CURVA, "a rede recusa a metade alta de s"
        assert (campos["chainId"], campos["nonce"]) == (84532, len(self.posicoes)), "posição repetida na fila"
        assert "0x" + bytes(campos["to"]).hex() == USDC.lower() and campos["value"] == 0
        assert campos["maxFeePerGas"] >= 1_000_000 + campos["maxPriorityFeePerGas"]
        assert campos["gas"] >= 90_000
        transferencia = self._executar(remetente, bytes(campos["data"]))
        assert transferencia, "a transação seria revertida"
        hash_ = "0x" + keccak(hexstr=bruta).hex()
        self.posicoes.append(hash_)
        self.transferencias[transferencia["nonce"].hex()] = {
            **transferencia, "hash": hash_, "bloco": self.bloco() + 1,
        }
        if self.falha == "resposta_do_envio_perdida":
            raise SemResposta("eth_sendRawTransaction")
        return hash_

    def eth_getLogs(self, filtro):
        de, ate = int(filtro["fromBlock"], 16), int(filtro["toBlock"], 16)
        assert ate - de < 200
        t = self.transferencias.get(filtro["topics"][2][2:])
        achou = t and de <= t["bloco"] <= ate
        return [{"transactionHash": t["hash"]}] if achou else []

    def eth_getTransactionReceipt(self, hash_):
        t = next(t for t in self.transferencias.values() if t["hash"] == hash_)
        topicos = [rede_base.TRANSFER, rede_base._topico(t["from"]), rede_base._topico(t["to"])]
        return {"status": "0x1", "logs": [{"address": USDC, "topics": topicos, "data": hex(t["value"])}]}


class LojasDeTeste:
    """Leva as chamadas até o código real das farmácias, sem HTTP."""

    def __init__(self, relogio, criar_tabela):
        self.fora_do_ar = False
        self.antes_do_pedido = lambda: None
        self.repositorios = {f: RepositorioDaLoja(criar_tabela(f, ["pk"])) for f in ("farmacia-alfa", "farmacia-beta")}
        self._lojas = {f: Loja(f, r, lambda: relogio.agora.timestamp()) for f, r in self.repositorios.items()}
        self.avisos = 0

    def _chamar(self, loja_id, rota, corpo=None, **parametros):
        if self.fora_do_ar:
            raise PedidoIncerto("sem resposta")
        evento = {"routeKey": rota, "pathParameters": parametros, "body": json.dumps(corpo)}
        resposta = atender(evento, self._lojas[loja_id])
        if resposta["statusCode"] >= 500:
            raise PedidoIncerto(resposta["statusCode"])
        return resposta["statusCode"], json.loads(resposta["body"])

    def oferta(self, farmacia, sku):
        if self.fora_do_ar:
            return None
        return validar_oferta(sku, self._chamar(farmacia["farmaciaId"], "GET /ofertas/{sku}", sku=sku)[1])

    def pedidos(self, farmacia):
        lojas, loja_id = self, farmacia["farmaciaId"]

        class Pedidos:
            def criar(self, referencia, oferta_id):
                lojas.antes_do_pedido()
                return lojas._chamar(loja_id, "POST /pedidos", {"referencia": referencia, "ofertaId": oferta_id})

            def informar_pagamento(self, referencia, oferta_id, transacao):
                lojas.avisos += 1
                corpo = {"ofertaId": oferta_id, "transacao": transacao.lower()}
                return lojas._chamar(loja_id, "POST /pedidos/{referencia}/pagamento", corpo, referencia=referencia)

            def consultar(self, referencia):
                return lojas._chamar(loja_id, "GET /pedidos/{referencia}", referencia=referencia)

        return Pedidos()


class Ambiente:
    def __init__(self):
        self.relogio = Relogio()
        self.kms = KmsLocal()
        self.chave = {n: ChaveKms(self.kms, n) for n in ("plataforma", "agente", "farmacia", "intrusa")}
        self.no = NoFalso(self.relogio)
        self.db = boto3.resource("dynamodb", region_name="us-east-1")
        chaves = {
            "mandatos": ["mandateId"], "produtos": ["sku"], "farmacias": ["farmaciaId"],
            "estoques": ["mandateId"], "compras": ["mandateId", "ciclo"],
            "excecoes": ["excecaoId"], "eventos": ["taskId", "ordem"],
        }
        for nome, chave in chaves.items():
            self._criar_tabela(nome, chave)
        self.lojas = LojasDeTeste(self.relogio, self._criar_tabela)
        self.repo = Repositorio(self.db, {nome: nome for nome in chaves})
        rede = RedeDePagamento("https://no.teste")
        rede._rpc = self.no.responder
        self.carteira = Carteira(self.kms, "carteira")
        self.servico = ServicoDeCompras(
            self.repo, self.lojas, rede,
            Chaves(self.chave["plataforma"], self.chave["agente"], self.chave["farmacia"]),
            self.carteira, agora=self.relogio, dormir=self.relogio.dormir,
        )
        self.retomados = []
        self.reconciliador = Reconciliador(self.servico, lambda *a: self.retomados.append(a))

        self.gravar_mandato()
        self.gravar_estoque(12)
        for sku, lab in ((LAB_A, "Laboratório A"), (LAB_B, "Laboratório B")):
            self.gravar("produtos", {**PRODUTO, "sku": sku, "laboratorio": lab})
        self.enderecos = {}
        for f in LIMITES["farmacias"]:
            self.enderecos[f["id"]] = Account.create().address
            self.gravar("farmacias", {
                "farmaciaId": f["id"], "nome": f["nome"], "urlBase": "https://loja.teste",
                "enderecoRecebimento": self.enderecos[f["id"]],
            })

    def _criar_tabela(self, nome, chave):
        return self.db.create_table(
            TableName=nome,
            KeySchema=[{"AttributeName": c, "KeyType": t} for c, t in zip(chave, ("HASH", "RANGE"))],
            AttributeDefinitions=[{"AttributeName": c, "AttributeType": "S"} for c in chave],
            BillingMode="PAY_PER_REQUEST",
        )

    def gravar(self, tabela, item):
        self.db.Table(tabela).put_item(Item=item)

    def mudar(self, tabela, chave, **campos):
        self.db.Table(tabela).update_item(
            Key=chave,
            UpdateExpression="SET " + ", ".join(f"#{c} = :{c}" for c in campos),
            ExpressionAttributeNames={f"#{c}": c for c in campos},
            ExpressionAttributeValues={f":{c}": v for c, v in campos.items()},
        )

    def emitir(self, regras=None, chave="plataforma", inicio=None, fim=None, **limites):
        inicio = inicio or self.relogio.agora - timedelta(days=1)
        return emitir_mandatos_abertos(
            {**REGRAS, **(regras or {})}, {**LIMITES, **limites}, self.chave[chave], self.chave["agente"],
            inicio, fim or inicio + timedelta(days=365),
        )

    def gravar_mandato(self, regras=None, contadores=None, **opcoes):
        self.gravar("mandatos", {
            "mandateId": MANDATO, "situacao": "ATIVO", **self.emitir(regras, **opcoes), **(contadores or {}),
        })

    def revogar(self):
        self.mudar("mandatos", {"mandateId": MANDATO}, situacao="REVOGADO")

    def gravar_estoque(self, comprimidos):
        self.gravar("estoques", {
            "mandateId": MANDATO, "comprimidos": comprimidos, "consumoDiario": 1,
            "medidoEm": para_texto(self.relogio.agora),
        })

    def ajustar(self, farmacia_id, sku, **campos):
        self.lojas.repositorios[farmacia_id].ajustar(sku, campos)

    def encarecer(self):
        """Todas as ofertas ficam acima do limite por compra."""
        self.ajustar("farmacia-alfa", LAB_A, precoCentavos=5200)
        self.ajustar("farmacia-alfa", LAB_B, precoCentavos=5600)
        self.ajustar("farmacia-beta", LAB_B, precoCentavos=5000)

    def aprovar(self, excecao_id, chave="plataforma", minutos=30):
        """O que o Serviço de Mandatos faz depois do MFA."""
        excecao = self.repo.excecao(excecao_id)
        fechados = aprovar_excecao(
            excecao, self.chave[chave], self.relogio.agora, self.relogio.agora + timedelta(minutes=minutos)
        )
        self.gravar("excecoes", {**excecao, **fechados, "situacao": "APROVADA"})

    def executar(self, operacao, ciclo=CICLO, **argumentos):
        return self.servico.executar(operacao, Sessao(MANDATO, ciclo), argumentos)

    def comprar(self, opcao=ALFA_A, ciclo=CICLO):
        return self.executar("propor_compra", ciclo, opcaoId=opcao, justificativa="Mesmo laboratório.")

    def compra(self, ciclo=CICLO):
        return self.repo.compra(MANDATO, ciclo)

    def consumo(self):
        m = self.repo.mandato(MANDATO)
        return m.get("totalGastoCentavos", 0), m.get("quantidadeCompras", 0), m.get("ultimaCompraEm")

    def excecoes(self):
        return self.db.Table("excecoes").scan()["Items"]

    def eventos(self, ciclo=CICLO):
        return [e["tipo"] for e in self.repo.eventos(f"{MANDATO}#{ciclo}")]

    @property
    def nada_foi_pago(self):
        return self.kms.assinaturas["carteira"] == 0 and not self.no.transferencias
