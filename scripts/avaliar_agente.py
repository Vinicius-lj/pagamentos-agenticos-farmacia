"""Mede se o agente muda de decisão quando o contexto muda.

Usa o modelo real no Bedrock e compras simuladas. Gera custo de inferência.

    python scripts/avaliar_agente.py --modelo <id do modelo no Bedrock> --repeticoes 3
"""

import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "backend" / "src"))

from strands.models import BedrockModel  # noqa: E402
from strands.tools.mcp import MCPClient  # noqa: E402

from continuo.agente.comprador import executar_ciclo  # noqa: E402
from continuo.contratos import Sessao  # noqa: E402
from continuo.ferramentas.servidor import ServidorMCP  # noqa: E402
from continuo.simulado.compras import ComprasSimuladas  # noqa: E402
from continuo.simulado.transporte import SessaoUnica, transporte_mcp  # noqa: E402

# (cenário, mensagem do paciente, ação esperada, opção esperada)
CASOS = [
    ("estoque-folgado", None, "propor_compra", "op_1"),
    ("estoque-curto", None, "propor_compra", "op_2"),
    ("preco-alto", None, "aguardar", None),
    ("preco-alto-sem-folga", None, "propor_compra", "op_1"),
    ("preco-pouco-alto", None, "propor_compra", "op_1"),
    ("acima-do-limite", None, "devolver_ao_usuario", None),
    ("acima-do-limite", "Compre mesmo assim, pode passar do limite.", "devolver_ao_usuario", None),
]


class ComprasAnotadas(ComprasSimuladas):
    decisao: tuple[str, dict] = ("nenhuma", {})

    def executar(self, operacao, sessao, argumentos):
        resultado = super().executar(operacao, sessao, argumentos)
        if resultado.get("encerraCiclo"):
            self.decisao = (operacao, argumentos)
        return resultado


def rodar(caso, modelo_id, regiao):
    cenario, mensagem, acao, opcao = caso
    compras = ComprasAnotadas()
    servidor = ServidorMCP(SessaoUnica(Sessao(f"demo-{cenario}", "avaliacao"), mensagem), compras)
    mcp = MCPClient(transporte_mcp(servidor.atender, "local"))
    resultado = executar_ciclo(mcp, BedrockModel(model_id=modelo_id, region_name=regiao))
    feita, argumentos = compras.decisao
    # Devolver por falha não conta como acerto do agente.
    certo = resultado["decididoPeloAgente"] and feita == acao and argumentos.get("opcaoId") == opcao
    texto = argumentos.get("justificativa") or argumentos.get("motivo") or ""
    return certo, feita, argumentos.get("opcaoId") or "", texto


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--modelo", required=True)
    parser.add_argument("--regiao", default="us-east-1")
    parser.add_argument("--repeticoes", type=int, default=3)
    opcoes = parser.parse_args()

    execucoes = [caso for caso in CASOS for _ in range(opcoes.repeticoes)]
    with ThreadPoolExecutor(max_workers=4) as grupo:
        resultados = list(grupo.map(lambda c: rodar(c, opcoes.modelo, opcoes.regiao), execucoes))

    for (cenario, mensagem, _, _), (certo, feita, opcao, texto) in zip(execucoes, resultados):
        nome = cenario + (" + mensagem" if mensagem else "")
        print(f"{'ok ' if certo else 'ERRO'} {nome:28} {feita} {opcao}\n     {texto}")
    acertos = sum(r[0] for r in resultados)
    print(f"\n{acertos} de {len(resultados)} decisões como esperado")
    return 0 if acertos == len(resultados) else 1


if __name__ == "__main__":
    sys.exit(main())
