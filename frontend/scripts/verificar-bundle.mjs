import { existsSync, readdirSync, readFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const FRONTEND_DIR = resolve(__dirname, "..");
const JSON_PATH = join(FRONTEND_DIR, "src", "services", "indicadoresSimulados.json");
const DIST_ASSETS_DIR = join(FRONTEND_DIR, "dist", "assets");

const CHAVES_PROIBIDAS = ["regioesBase", "regioesBrutas"];
const CAMPOS_NUMERICOS_REGIAO = [
  "pacientes",
  "pctAderentesManual",
  "pctAderentesContinuo",
  "diasSemRemedioManualMes",
  "diasSemRemedioContinuoMes",
];

function verificarJson() {
  const texto = readFileSync(JSON_PATH, "utf8");
  for (const chave of CHAVES_PROIBIDAS) {
    if (texto.includes(`"${chave}"`)) {
      throw new Error(`JSON do frontend contém chave proibida: ${chave}`);
    }
  }
  const dados = JSON.parse(texto);
  const ocultas = dados.regioes.filter((r) => r.oculta === true);
  if (ocultas.length < 2) {
    throw new Error(`Esperado pelo menos 2 regiões ocultas no JSON, encontrado ${ocultas.length}.`);
  }
  for (const regiao of ocultas) {
    for (const campo of CAMPOS_NUMERICOS_REGIAO) {
      if (regiao[campo] !== null) {
        throw new Error(`Região oculta "${regiao.regiao}" expõe "${campo}"=${regiao[campo]} no JSON.`);
      }
    }
  }
  return ocultas.map((r) => r.regiao);
}

function escaparRegex(texto) {
  return texto.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function verificarBundle(regioesOcultas) {
  if (!existsSync(DIST_ASSETS_DIR)) {
    throw new Error(`Pasta de bundle não encontrada: ${DIST_ASSETS_DIR}`);
  }
  const arquivosJs = readdirSync(DIST_ASSETS_DIR).filter((nome) => nome.endsWith(".js"));
  if (arquivosJs.length === 0) {
    throw new Error(`Nenhum arquivo .js encontrado em ${DIST_ASSETS_DIR}`);
  }

  let ocorrenciasOcultasVerificadas = 0;
  for (const arquivo of arquivosJs) {
    const conteudo = readFileSync(join(DIST_ASSETS_DIR, arquivo), "utf8");

    for (const chave of CHAVES_PROIBIDAS) {
      if (conteudo.includes(chave)) {
        throw new Error(`Bundle ${arquivo} contém chave proibida: ${chave}`);
      }
    }

    for (const nomeRegiao of regioesOcultas) {
      const escaped = escaparRegex(nomeRegiao);
      // Verifica qualquer literal de objeto contendo `regiao:"<nome>"` (ou backticks/aspas simples do minificador).
      const regex = new RegExp(`\\{[^{}]*regiao\\s*:\\s*["'\`]${escaped}["'\`][^{}]*\\}`, "g");
      const encontrados = conteudo.match(regex) ?? [];
      for (const trecho of encontrados) {
        ocorrenciasOcultasVerificadas += 1;
        const ocultaOk = /oculta\s*:\s*(?:true|!0)/.test(trecho);
        const pacientesNull = /pacientes\s*:\s*null/.test(trecho);
        const metricasNull =
          /pctAderentesManual\s*:\s*null/.test(trecho) &&
          /pctAderentesContinuo\s*:\s*null/.test(trecho) &&
          /diasSemRemedioManualMes\s*:\s*null/.test(trecho) &&
          /diasSemRemedioContinuoMes\s*:\s*null/.test(trecho);
        if (!ocultaOk || !pacientesNull || !metricasNull) {
          throw new Error(
            `Bundle ${arquivo} contém dados não suprimidos para região oculta "${nomeRegiao}": ${trecho}`,
          );
        }
      }
    }
  }

  if (ocorrenciasOcultasVerificadas < regioesOcultas.length) {
    throw new Error(
      `Verificação de bundle não encontrou todos os objetos das regiões ocultas (${regioesOcultas.join(", ")}).`,
    );
  }
  return { arquivosJs, ocorrenciasOcultasVerificadas };
}

const regioesOcultas = verificarJson();
const { arquivosJs, ocorrenciasOcultasVerificadas } = verificarBundle(regioesOcultas);
console.log(
  `Privacidade OK no JSON e no bundle (${arquivosJs.join(", ")}): ` +
    `nenhuma contagem ou métrica para regiões ocultas (${regioesOcultas.join(", ")}), ` +
    `${ocorrenciasOcultasVerificadas} objetos verificados.`,
);
