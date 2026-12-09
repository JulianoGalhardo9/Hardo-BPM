/* Converte o desenho BPMN (bpmn-js) nas etapas, setas e raias que o motor executa. */
import type { Etapa, Processo, Raia, TipoEtapa } from "@/api";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Elemento = any;

const NOS = new Set([
  "bpmn:StartEvent", "bpmn:EndEvent", "bpmn:UserTask", "bpmn:Task", "bpmn:ManualTask",
  "bpmn:SendTask", "bpmn:ReceiveTask", "bpmn:ServiceTask", "bpmn:ScriptTask", "bpmn:ExclusiveGateway",
  "bpmn:CallActivity",
]);
/** Atividades feitas por pessoas (a função da raia). Send e receive task também ficam com a função. */
const HUMANOS = new Set(["bpmn:UserTask", "bpmn:Task", "bpmn:ManualTask", "bpmn:SendTask", "bpmn:ReceiveTask"]);

export const ehNo = (e: Elemento) => NOS.has(e.type);
export const ehHumano = (tipo?: string) => !!tipo && HUMANOS.has(tipo);

/** Id do BPMN -> id de etapa válido (minúsculas, letras, números e _). */
export function idEtapa(idBpmn: string) {
  const s = idBpmn.toLowerCase().replace(/[^a-z0-9_]/g, "_").slice(0, 60);
  return /^[a-z]/.test(s) ? s : `e_${s}`.slice(0, 60);
}

const TITULO_PADRAO: Record<TipoEtapa, string> = {
  inicio: "Início", fim: "Fim", tarefa: "Tarefa", aprovacao: "Aprovação",
  automacao: "Automação", regra: "Decisão", aviso: "Aviso", subprocesso: "Iniciar processo",
};

/** Setas de uma atividade que não são o caminho normal: o rótulo diz qual é. */
export const ROTULO_REPROVAR = "Reprovado";
export const ROTULO_VENCER = "Prazo vencido";
const norm = (s: string | undefined) =>
  (s ?? "").trim().toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "");
/** Para onde vai a seta: o caminho normal, "se reprovar" ou "se o prazo vencer". */
export function papelDaSeta(rotulo: string | undefined): "normal" | "reprovar" | "vencer" {
  const r = norm(rotulo);
  if (r.startsWith("reprova") || r === "devolvido") return "reprovar";
  if (r.startsWith("prazo") || r === "vencido") return "vencer";
  return "normal";
}

function tipoEtapa(e: Elemento, anterior?: Etapa): TipoEtapa {
  switch (e.type) {
    case "bpmn:StartEvent": return "inicio";
    case "bpmn:EndEvent": return "fim";
    case "bpmn:ServiceTask":
    case "bpmn:ScriptTask": return "automacao";
    case "bpmn:ExclusiveGateway": return "regra";
    case "bpmn:CallActivity": return "subprocesso";
    default: return anterior?.tipo === "aprovacao" ? "aprovacao" : "tarefa";
  }
}

export function raiaDoElemento(e: Elemento, raias: Elemento[]): Elemento | undefined {
  return raias.find((l) => (l.businessObject.flowNodeRef ?? []).includes(e.businessObject));
}

export function converter(
  elementos: Elemento[],
  processo: Processo,
  tiposNovos: Record<string, TipoEtapa>,
): Pick<Processo, "etapas" | "transicoes" | "raias"> {
  const anteriores = new Map(processo.etapas.map((e) => [e.id, e]));
  const raiasAnteriores = new Map(processo.raias.map((r) => [r.id, r]));
  const lanes = elementos.filter((e) => e.type === "bpmn:Lane");
  const nos = elementos.filter(ehNo);
  const setas = elementos.filter((e) => e.type === "bpmn:SequenceFlow");

  const raias: Raia[] = lanes.map((l) => ({
    id: l.id,
    nome: l.businessObject.name || "Raia",
    responsavel: raiasAnteriores.get(l.id)?.responsavel ?? null,
  }));
  const raiaPorId = new Map(raias.map((r) => [r.id, r]));

  const varios = nos.filter((n) => n.type === "bpmn:StartEvent").length > 1;
  const etapas: Etapa[] = nos.map((n) => {
    const id = idEtapa(n.id);
    const ant = anteriores.get(id);
    // o tipo escolhido na paleta só vale enquanto a forma continua sendo uma atividade humana
    const tipo = ehHumano(n.type) && tiposNovos[n.id] ? tiposNovos[n.id] : tipoEtapa(n, ant);
    const humana = tipo === "aprovacao" || tipo === "tarefa";
    const lane = raiaDoElemento(n, lanes);
    const raia = lane ? raiaPorId.get(lane.id) : undefined;
    const saidas = setas.filter((s) => s.businessObject.sourceRef?.id === n.id);
    const alvo = (rotulo: string) => {
      const s = saidas.find((x) => (x.businessObject.name ?? "").trim().toLowerCase() === rotulo);
      return s ? idEtapa(s.businessObject.targetRef.id) : null;
    };
    const alvoDoPapel = (papel: "reprovar" | "vencer") => {
      const s = saidas.find((x) => papelDaSeta(x.businessObject.name) === papel && x.businessObject.targetRef);
      return s ? idEtapa(s.businessObject.targetRef.id) : null;
    };
    // processo com mais de um início: quem abre por cada um é a função da raia em que ele está
    const funcaoDaRaia = raia?.responsavel?.funcao ? { ...raia.responsavel, descricao: raia.nome } : null;
    // prazo: aprovação começa com 2 dias úteis; tarefa começa sem prazo (pode ganhar um)
    const prazo = ant && (ant.tipo === "aprovacao" || ant.tipo === "tarefa")
      ? ant.prazoDiasUteis
      : tipo === "aprovacao" ? 2 : null;
    return {
      id,
      tipo,
      titulo: n.businessObject.name || TITULO_PADRAO[tipo],
      responsavel: humana && raia?.responsavel
        ? { ...raia.responsavel, descricao: raia.nome }
        : tipo === "inicio" && varios ? funcaoDaRaia : null,
      prazoDiasUteis: humana ? prazo : null,
      procedure: tipo === "automacao" ? (ant?.procedure ?? null) : null,
      parametros: tipo === "automacao" || tipo === "subprocesso" ? (ant?.parametros ?? {}) : {},
      se: tipo === "regra" ? (ant?.se ?? null) : null,
      entao: tipo === "regra" ? alvo("sim") : null,
      senao: tipo === "regra" ? alvo("não") ?? alvo("nao") : null,
      posicao: null,
      campos: humana || tipo === "inicio" ? (ant?.campos ?? {}) : {},
      aoVencer: humana ? alvoDoPapel("vencer") : null,
      aoReprovar: tipo === "aprovacao" ? alvoDoPapel("reprovar") : null,
      processoDestino: tipo === "subprocesso" ? (ant?.processoDestino ?? null) : null,
    };
  });

  const ids = new Set(etapas.map((e) => e.id));
  const vistos = new Set<string>();
  const transicoes: [string, string][] = [];
  for (const s of setas) {
    const de = s.businessObject.sourceRef;
    const para = s.businessObject.targetRef;
    if (!de || !para || de.$type === "bpmn:ExclusiveGateway") continue;
    if (papelDaSeta(s.businessObject.name) !== "normal") continue; // "se reprovar" e "se o prazo vencer"
    const a = idEtapa(de.id);
    const b = idEtapa(para.id);
    if (!ids.has(a) || !ids.has(b) || vistos.has(a)) continue;
    vistos.add(a);
    transicoes.push([a, b]);
  }
  return { etapas, transicoes, raias };
}
