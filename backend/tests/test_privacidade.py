"""Testes de acesso e privacidade dos indicadores agregados (backend e JSONs)."""

import json
from pathlib import Path

from continuo.indicadores.handler import handler, montar_resposta_indicadores
from continuo.indicadores.privacidade import (
    MINIMO_PACIENTES_VISIVEL,
    encontrar_campos_proibidos,
    proteger_grupos,
)

RAIZ = Path(__file__).resolve().parent.parent.parent
JSON_BACKEND = RAIZ / "backend" / "src" / "continuo" / "indicadores" / "resultado_simulado.json"
JSON_FRONTEND = RAIZ / "frontend" / "src" / "services" / "indicadoresSimulados.json"


def _evento(grupos: str = "[operadora]") -> dict:
    return {
        "requestContext": {
            "authorizer": {
                "jwt": {
                    "claims": {
                        "sub": "usr_op_1",
                        "auth_time": "1800000000",
                        "cognito:groups": grupos,
                    }
                }
            }
        }
    }


def _grupo(regiao: str, pacientes: int, manual: float = 50.0, continuo: float = 95.0) -> dict:
    return {
        "regiao": regiao,
        "pacientes": pacientes,
        "pctAderentesManual": manual,
        "pctAderentesContinuo": continuo,
        "diasSemRemedioManualMes": 4.2,
        "diasSemRemedioContinuoMes": 0.3,
    }


def test_limiar_minimo_e_dez():
    assert MINIMO_PACIENTES_VISIVEL == 10


def test_operadora_recebe_200_sem_campos_individuais_nem_contagens_ocultas():
    resposta = handler(_evento("[operadora]"), None)
    assert resposta["statusCode"] == 200
    payload = json.loads(resposta["body"])
    assert payload["dadosSimulados"] is True
    assert payload["usaLlm"] is False
    assert encontrar_campos_proibidos(payload) == []
    assert "regioesBase" not in payload.get("hipoteses", {})
    assert "regioesBrutas" not in payload

    ocultos = [r for r in payload["regioes"] if r["oculta"]]
    assert len(ocultos) >= 2
    for r in ocultos:
        assert r["pacientes"] is None
        assert r["pctAderentesManual"] is None
        assert r["pctAderentesContinuo"] is None
        assert r["diasSemRemedioManualMes"] is None
        assert r["diasSemRemedioContinuoMes"] is None


def test_jsons_exportados_nao_contem_contagens_nem_metricas_de_grupos_ocultos():
    for caminho in (JSON_BACKEND, JSON_FRONTEND):
        texto = caminho.read_text(encoding="utf-8")
        assert '"regioesBase"' not in texto, f"regioesBase vazou em {caminho}"
        assert '"regioesBrutas"' not in texto, f"regioesBrutas vazou em {caminho}"
        dados = json.loads(texto)
        assert encontrar_campos_proibidos(dados) == []
        ocultos = [r for r in dados["regioes"] if r["oculta"]]
        assert len(ocultos) >= 2
        for r in ocultos:
            assert r["pacientes"] is None
            assert r["pctAderentesManual"] is None
            assert r["pctAderentesContinuo"] is None
            assert r["diasSemRemedioManualMes"] is None
            assert r["diasSemRemedioContinuoMes"] is None


def test_paciente_recebe_403():
    resposta = handler(_evento("[paciente]"), None)
    assert resposta["statusCode"] == 403


def test_sem_grupo_recebe_403():
    resposta = handler(_evento(""), None)
    assert resposta["statusCode"] == 403


def test_sem_token_recebe_401():
    resposta = handler({}, None)
    assert resposta["statusCode"] == 401


def test_supressao_complementar_quando_ha_um_unico_grupo_menor_que_10():
    brutos = [
        _grupo("Sudeste", 48),
        _grupo("Nordeste", 24),
        _grupo("Sul", 14),
        _grupo("Centro-Oeste", 10),
        _grupo("Norte", 4),
    ]
    protegidos = proteger_grupos(brutos)
    por_nome = {g["regiao"]: g for g in protegidos}

    assert por_nome["Sudeste"]["oculta"] is False
    assert por_nome["Nordeste"]["oculta"] is False
    assert por_nome["Sul"]["oculta"] is False

    # Norte (< 10) aciona supressão primária; Centro-Oeste (10) é ocultado para
    # impedir descobrir Norte por subtração do total (100 - 96 = 4).
    assert por_nome["Norte"]["oculta"] is True
    assert por_nome["Centro-Oeste"]["oculta"] is True
    for nome in ("Norte", "Centro-Oeste"):
        assert por_nome[nome]["pacientes"] is None
        assert por_nome[nome]["pctAderentesManual"] is None
        assert por_nome[nome]["pctAderentesContinuo"] is None
        assert por_nome[nome]["diasSemRemedioManualMes"] is None
        assert por_nome[nome]["diasSemRemedioContinuoMes"] is None


def test_supressao_complementar_quando_soma_dos_grupos_ocultos_e_menor_que_10():
    brutos = [
        _grupo("Sudeste", 60),
        _grupo("Nordeste", 20),
        _grupo("Sul", 13),
        _grupo("Centro-Oeste", 4),
        _grupo("Norte", 3),
    ]
    protegidos = proteger_grupos(brutos)
    por_nome = {g["regiao"]: g for g in protegidos}

    # Centro-Oeste (4) + Norte (3) = 7 < 10 -> também oculta Sul (13) => soma oculta = 20.
    assert por_nome["Centro-Oeste"]["oculta"] is True
    assert por_nome["Norte"]["oculta"] is True
    assert por_nome["Sul"]["oculta"] is True
    assert por_nome["Sudeste"]["oculta"] is False
    assert por_nome["Nordeste"]["oculta"] is False


def test_dois_grupos_menores_que_10_somando_10_ou_mais_nao_ocultam_terceiro():
    brutos = [
        _grupo("Sudeste", 50),
        _grupo("Nordeste", 20),
        _grupo("Sul", 16),
        _grupo("Centro-Oeste", 8),
        _grupo("Norte", 6),
    ]
    protegidos = proteger_grupos(brutos)
    por_nome = {g["regiao"]: g for g in protegidos}

    assert por_nome["Centro-Oeste"]["oculta"] is True
    assert por_nome["Norte"]["oculta"] is True
    assert por_nome["Sul"]["oculta"] is False
    assert por_nome["Nordeste"]["oculta"] is False
    assert por_nome["Sudeste"]["oculta"] is False


def test_todos_grupos_com_10_ou_mais_permanecem_visiveis():
    brutos = [
        _grupo("Sudeste", 50),
        _grupo("Nordeste", 25),
        _grupo("Sul", 15),
        _grupo("Centro-Oeste", 10),
    ]
    protegidos = proteger_grupos(brutos)
    assert all(not g["oculta"] for g in protegidos)


def test_montar_resposta_indicadores_aplica_supressao_e_remove_regioes_brutas():
    resposta = montar_resposta_indicadores(
        {
            "populacaoSimulada": 100,
            "regioesBrutas": [
                _grupo("Sudeste", 48),
                _grupo("Nordeste", 24),
                _grupo("Sul", 14),
                _grupo("Centro-Oeste", 10),
                _grupo("Norte", 4),
            ],
            "hipoteses": {
                "regioesBase": [{"regiao": "Norte", "pacientes": 4}],
                "coorteFixa": True,
            },
        }
    )
    assert "regioesBrutas" not in resposta
    assert "regioesBase" not in resposta["hipoteses"]
    ocultas = {g["regiao"] for g in resposta["regioes"] if g["oculta"]}
    assert ocultas == {"Centro-Oeste", "Norte"}
