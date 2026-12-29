"""Transferência de USDC de teste na Base Sepolia, assinada no KMS."""

from datetime import datetime

from continuo.compras import evm
from continuo.contratos import REDE, USDC, USDC_DOMINIO, nonce_do_pagamento, valor_do_pagamento
from continuo.rede import Rede

CHAIN_ID = int(REDE.split(":")[1])
VALIDADE_S = 180
_SELETOR = evm.keccak256(
    b"transferWithAuthorization(address,address,uint256,uint256,uint256,bytes32,uint8,bytes32,bytes32)"
)[:4]
_GORJETA = 1_000_000  # 0,001 gwei por unidade de gás, suficiente na testnet


class RedeDePagamento(Rede):
    """Acrescenta o envio de transações à consulta feita por `Rede`."""

    def taxa_base(self) -> int:
        return int(self._rpc("eth_getBlockByNumber", "latest", False)["baseFeePerGas"], 16)

    def proxima_posicao(self, endereco: str) -> int:
        return int(self._rpc("eth_getTransactionCount", endereco, "pending"), 16)

    def estimar_gas(self, de: str, para: str, dados: bytes) -> int:
        """Também simula: falha se faltar USDC ou se a autorização já tiver sido usada."""
        return int(self._rpc("eth_estimateGas", {"from": de, "to": para, "data": "0x" + dados.hex()}), 16)

    def enviar(self, transacao: str) -> str:
        return self._rpc("eth_sendRawTransaction", transacao)


class Carteira:
    """Carteira de teste: chave ECC_SECG_P256K1, usada somente pelo Serviço de Compras."""

    def __init__(self, kms, chave_id: str):
        self._kms = kms
        self._chave_id = chave_id
        self._endereco = None

    @property
    def endereco(self) -> str:
        if self._endereco is None:
            der = self._kms.get_public_key(KeyId=self._chave_id)["PublicKey"]
            self._endereco = evm.endereco_da_chave_publica(der)
        return self._endereco

    def _assinar(self, digest: bytes) -> bytes:
        """r || s || v. O KMS assina qualquer digest de 32 bytes, inclusive um Keccak-256."""
        der = self._kms.sign(
            KeyId=self._chave_id,
            Message=digest,
            MessageType="DIGEST",
            SigningAlgorithm="ECDSA_SHA_256",
        )["Signature"]
        return bytes.fromhex(evm.assinatura_evm(digest, der, self.endereco)[2:])

    def autorizar(self, referencia: str, destinatario: str, centavos: int, agora: datetime) -> dict:
        """Campos da EIP-3009. O nonce depende só do mandato e do ciclo."""
        instante = int(agora.timestamp())
        return {
            "from": self.endereco,
            "to": destinatario,
            "value": str(valor_do_pagamento(centavos)),
            "validAfter": str(instante - 60),  # tolera diferença de relógio com a rede
            "validBefore": str(instante + VALIDADE_S),
            "nonce": nonce_do_pagamento(referencia),
        }

    def preparar(self, autorizacao: dict, rede: RedeDePagamento) -> str:
        """Transação assinada e pronta. Nada foi enviado ainda."""
        assinatura = self._assinar(
            evm.digest_transferencia(
                autorizacao, USDC, CHAIN_ID, USDC_DOMINIO["name"], USDC_DOMINIO["version"]
            )
        )
        dados = _SELETOR
        for campo in ("from", "to", "value", "validAfter", "validBefore", "nonce"):
            valor = autorizacao[campo]
            dados += bytes.fromhex(evm.palavra_hex(int(valor) if valor.isdecimal() else valor)[2:])
        dados += bytes([assinatura[64]]).rjust(32, b"\x00") + assinatura[:64]

        gas = rede.estimar_gas(self.endereco, USDC, dados) * 12 // 10
        transacao = [
            CHAIN_ID,
            rede.proxima_posicao(self.endereco),
            _GORJETA,
            2 * rede.taxa_base() + _GORJETA,
            gas,
            bytes.fromhex(USDC[2:]),
            0,
            dados,
            [],
        ]
        sig = self._assinar(evm.keccak256(b"\x02" + evm.rlp(transacao)))
        transacao += [
            sig[64] - 27,
            int.from_bytes(sig[:32], "big"),
            int.from_bytes(sig[32:64], "big"),
        ]
        return "0x02" + evm.rlp(transacao).hex()
