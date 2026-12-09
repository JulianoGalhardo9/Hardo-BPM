import type { Campo, Processo } from "../api";

export const ROTULO_ETAPA: Record<string, string> = {
  inicio: "Início",
  aprovacao: "Aprovação",
  tarefa: "Tarefa",
  regra: "Regra",
  automacao: "Automação",
  aviso: "Aviso",
  fim: "Fim",
};

/** "Nome do Funcionário" -> "nome_do_funcionario" (id válido para campo ou etapa). */
export function slug(texto: string, prefixo = "campo") {
  const s = texto
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 50);
  return /^[a-z]/.test(s) ? s : `${prefixo}_${s || "novo"}`;
}

export function idUnico(base: string, existentes: Set<string>) {
  let id = base;
  for (let n = 2; existentes.has(id); n++) id = `${base}_${n}`;
  return id;
}

export const todosCampos = (p: Processo): Campo[] =>
  p.formulario.passos.flatMap((ps) => ps.secoes.flatMap((s) => s.campos));

const normalizar = (s: string) => s.replace(/^[@$]/, "").toLowerCase().replace(/[^a-z0-9]/g, "");

/**
 * Liga cada parâmetro da procedure ao campo de nome mais parecido (a TI só confere).
 * "@filial" -> "filial", "@chapa" -> "funcionario_chapa", "@protocolo" -> "$protocolo".
 */
export function ligarParametros(
  parametros: string[],
  campos: Campo[],
  atuais: Record<string, string> = {},
): Record<string, string> {
  const ligados: Record<string, string> = {};
  for (const param of parametros) {
    if (atuais[param]) {
      ligados[param] = atuais[param];
      continue;
    }
    const alvo = normalizar(param);
    if (alvo === "protocolo") ligados[param] = "$protocolo";
    else if (alvo === "solicitante") ligados[param] = "$solicitante";
    else {
      let melhor: { id: string; pontos: number } | null = null;
      for (const c of campos) {
        const id = normalizar(c.id);
        const pontos = id === alvo ? 3 : id.endsWith(alvo) || alvo.endsWith(id) ? 2 : id.includes(alvo) ? 1 : 0;
        if (pontos && (!melhor || pontos > melhor.pontos)) melhor = { id: c.id, pontos };
      }
      if (melhor) ligados[param] = melhor.id;
    }
  }
  return ligados;
}
