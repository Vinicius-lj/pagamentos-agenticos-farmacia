"""Matemática pública da EVM em Python puro: Keccak-256, RLP, EIP-712 e formato da assinatura.

A chave privada nunca passa por aqui: quem assina é o KMS. Este módulo só prepara o que
será assinado e converte a resposta. Os testes conferem tudo contra a `eth-account`.
"""

_MASCARA = (1 << 64) - 1
_P = 2**256 - 2**32 - 977
_N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
_G = (
    0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798,
    0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8,
)


def _girar(valor: int, n: int) -> int:
    n %= 64
    return ((valor << n) | (valor >> (64 - n))) & _MASCARA


def _keccak_f(a: list[list[int]]) -> None:
    lfsr = 1
    for _ in range(24):
        c = [a[x][0] ^ a[x][1] ^ a[x][2] ^ a[x][3] ^ a[x][4] for x in range(5)]
        for x in range(5):
            d = c[(x - 1) % 5] ^ _girar(c[(x + 1) % 5], 1)
            for y in range(5):
                a[x][y] ^= d
        x, y, atual = 1, 0, a[1][0]
        for t in range(24):
            x, y = y, (2 * x + 3 * y) % 5
            atual, a[x][y] = a[x][y], _girar(atual, (t + 1) * (t + 2) // 2)
        for y in range(5):
            linha = [a[x][y] for x in range(5)]
            for x in range(5):
                a[x][y] = linha[x] ^ (~linha[(x + 1) % 5] & linha[(x + 2) % 5] & _MASCARA)
        for j in range(7):
            if lfsr & 1:
                a[0][0] ^= 1 << ((1 << j) - 1)
            lfsr = (lfsr << 1) ^ (0x171 if lfsr & 0x80 else 0)


def keccak256(dados: bytes) -> bytes:
    """Keccak-256 original do Ethereum. É diferente do `hashlib.sha3_256`."""
    taxa = 136
    bloco = bytearray(dados) + b"\x01"
    bloco += b"\x00" * (-len(bloco) % taxa)
    bloco[-1] |= 0x80
    a = [[0] * 5 for _ in range(5)]
    for inicio in range(0, len(bloco), taxa):
        for i in range(taxa // 8):
            pos = inicio + 8 * i
            a[i % 5][i // 5] ^= int.from_bytes(bloco[pos : pos + 8], "little")
        _keccak_f(a)
    return b"".join(a[i % 5][i // 5].to_bytes(8, "little") for i in range(4))


def _somar(p, q):
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0]:
        if (p[1] + q[1]) % _P == 0:
            return None
        m = 3 * p[0] * p[0] * pow(2 * p[1], -1, _P)
    else:
        m = (q[1] - p[1]) * pow(q[0] - p[0], -1, _P)
    x = (m * m - p[0] - q[0]) % _P
    return x, (m * (p[0] - x) - p[1]) % _P


def _multiplicar(k: int, ponto):
    resultado = None
    while k:
        if k & 1:
            resultado = _somar(resultado, ponto)
        ponto = _somar(ponto, ponto)
        k >>= 1
    return resultado


def _recuperar(digest: bytes, r: int, s: int, paridade: int):
    y = pow((pow(r, 3, _P) + 7) % _P, (_P + 1) // 4, _P)
    if y % 2 != paridade:
        y = _P - y
    inverso = pow(r, -1, _N)
    z = int.from_bytes(digest, "big")
    return _somar(
        _multiplicar(-z * inverso % _N, _G), _multiplicar(s * inverso % _N, (r, y))
    )


def _endereco_do_ponto(ponto) -> str:
    bruto = keccak256(ponto[0].to_bytes(32, "big") + ponto[1].to_bytes(32, "big"))[-20:].hex()
    soma = keccak256(bruto.encode()).hex()
    return "0x" + "".join(c.upper() if int(h, 16) >= 8 else c for c, h in zip(bruto, soma))


def endereco_da_chave_publica(der: bytes) -> str:
    """Endereço da carteira a partir do `GetPublicKey` do KMS (DER, ponto não comprimido)."""
    if len(der) < 65 or der[-65] != 4:
        raise ValueError("Chave pública em formato inesperado")
    return _endereco_do_ponto(
        (int.from_bytes(der[-64:-32], "big"), int.from_bytes(der[-32:], "big"))
    )


def _ler_der(der: bytes) -> tuple[int, int]:
    def ler(pos):
        if der[pos] != 2:
            raise ValueError("DER inválido")
        fim = pos + 2 + der[pos + 1]
        return int.from_bytes(der[pos + 2 : fim], "big"), fim

    if der[0] != 0x30:
        raise ValueError("DER inválido")
    r, pos = ler(2)
    s, _ = ler(pos)
    return r, s


def assinatura_evm(digest: bytes, der: bytes, endereco: str) -> str:
    """Converte a assinatura DER do KMS para r || s || v, o formato aceito pelo contrato do USDC."""
    r, s = _ler_der(der)
    s = min(s, _N - s)  # o contrato recusa a metade alta de s
    for paridade in (0, 1):
        if _endereco_do_ponto(_recuperar(digest, r, s, paridade)) == endereco:
            return "0x" + (r.to_bytes(32, "big") + s.to_bytes(32, "big") + bytes([27 + paridade])).hex()
    raise ValueError("Assinatura não corresponde à carteira")


def _palavra(valor) -> bytes:
    if isinstance(valor, int):
        return valor.to_bytes(32, "big")
    bruto = bytes.fromhex(valor.removeprefix("0x"))
    return bruto.rjust(32, b"\x00")


def palavra_hex(valor) -> str:
    return "0x" + _palavra(valor).hex()


def digest_transferencia(autorizacao: dict, contrato: str, chain_id: int, nome: str, versao: str) -> bytes:
    """Hash EIP-712 de `TransferWithAuthorization` (EIP-3009)."""
    dominio = keccak256(
        keccak256(
            b"EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)"
        )
        + keccak256(nome.encode())
        + keccak256(versao.encode())
        + _palavra(chain_id)
        + _palavra(contrato)
    )
    mensagem = keccak256(
        keccak256(
            b"TransferWithAuthorization(address from,address to,uint256 value,"
            b"uint256 validAfter,uint256 validBefore,bytes32 nonce)"
        )
        + _palavra(autorizacao["from"])
        + _palavra(autorizacao["to"])
        + _palavra(int(autorizacao["value"]))
        + _palavra(int(autorizacao["validAfter"]))
        + _palavra(int(autorizacao["validBefore"]))
        + _palavra(autorizacao["nonce"])
    )
    return keccak256(b"\x19\x01" + dominio + mensagem)


def rlp(valor) -> bytes:
    """Codificação das transações do Ethereum: inteiros, bytes e listas."""
    if isinstance(valor, list):
        corpo, base = b"".join(rlp(v) for v in valor), 0xC0
    else:
        if isinstance(valor, int):
            valor = valor.to_bytes((valor.bit_length() + 7) // 8, "big")
        if len(valor) == 1 and valor[0] < 0x80:
            return valor
        corpo, base = valor, 0x80
    if len(corpo) <= 55:
        return bytes([base + len(corpo)]) + corpo
    tamanho = len(corpo).to_bytes((len(corpo).bit_length() + 7) // 8, "big")
    return bytes([base + 55 + len(tamanho)]) + tamanho + corpo
