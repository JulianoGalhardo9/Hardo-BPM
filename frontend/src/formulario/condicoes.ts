// Mesmo interpretador da API (backend/app/formularios/condicoes.py): operadores fixos, sem eval.
import type { Campo, Condicao } from "../api";
import { confere } from "./mascara";

export type Respostas = Record<string, unknown>;

const vazio = (v: unknown) =>
  v === null || v === undefined || v === "" || (Array.isArray(v) && v.length === 0);

const numero = (v: unknown) => (typeof v === "boolean" ? NaN : Number(v));

function comparar(fn: (a: number, b: number) => boolean) {
  return (a: unknown, b: unknown) => {
    if (vazio(a)) return false;
    const x = numero(a);
    const y = numero(b);
    return !Number.isNaN(x) && !Number.isNaN(y) && fn(x, y);
  };
}

const OPERADORES: Record<string, (a: unknown, b: unknown) => boolean> = {
  // resposta de escolha múltipla é uma lista: "=" quer dizer "tem essa opção marcada"
  "=": (a, b) => (Array.isArray(a) ? a.includes(b) : a === b),
  "!=": (a, b) => (Array.isArray(a) ? !a.includes(b) : a !== b),
  ">": comparar((a, b) => a > b),
  ">=": comparar((a, b) => a >= b),
  "<": comparar((a, b) => a < b),
  "<=": comparar((a, b) => a <= b),
  contem: (a, b) =>
    Array.isArray(a)
      ? a.includes(b)
      : typeof a === "string" && a.toLowerCase().includes(String(b).toLowerCase()),
  vazio: (a) => vazio(a),
  preenchido: (a) => !vazio(a),
};

export function avaliar(c: Condicao | null | undefined, r: Respostas): boolean {
  if (!c) return true;
  if ("e" in c) return c.e.every((x) => avaliar(x, r));
  if ("ou" in c) return c.ou.some((x) => avaliar(x, r));
  if ("nao" in c) return !avaliar(c.nao, r);
  const op = OPERADORES[c.op];
  return op ? op(r[c.campo], c.valor) : false;
}

export const visivel = (campo: Campo, r: Respostas) => avaliar(campo.mostrarQuando, r);

/** Data a `dias` de hoje, no formato do campo (aaaa-mm-dd), no fuso de quem está usando. */
export function diaRelativo(dias: number): string {
  const d = new Date();
  d.setDate(d.getDate() + dias);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

const br = (iso: string) => iso.split("-").reverse().join("/");

/** Data antes do mínimo ou depois do máximo do campo (em dias a partir de hoje). */
export function foraDoLimite(c: Campo, valor: string): string | null {
  if (c.dataMin != null && valor < diaRelativo(c.dataMin)) return `A data não pode ser antes de ${br(diaRelativo(c.dataMin))}.`;
  if (c.dataMax != null && valor > diaRelativo(c.dataMax)) return `A data não pode ser depois de ${br(diaRelativo(c.dataMax))}.`;
  return null;
}

export function errosDoPasso(campos: Campo[], r: Respostas): Record<string, string> {
  const erros: Record<string, string> = {};
  for (const c of campos) {
    if (c.tipo === "informativo" || !visivel(c, r)) continue;
    const valor = r[c.id];
    if (c.tipo === "consulta") {
      // botão obrigatório: guarda true ao ser apertado (volta a vazio se mudar o que ele envia)
      if (c.obrigatorio && valor !== true) erros[c.id] = `Aperte o botão “${c.rotulo}”.`;
      continue;
    }
    if (c.obrigatorio && vazio(valor)) {
      erros[c.id] = c.tipo === "tabela" ? "Adicione pelo menos uma linha." : "Campo obrigatório.";
      continue;
    }
    if (c.tipo === "data" && typeof valor === "string" && valor) {
      const fora = foraDoLimite(c, valor);
      if (fora) {
        erros[c.id] = fora;
        continue;
      }
    }
    if ((c.tipo === "texto" || c.tipo === "numero") && c.mascara && !vazio(valor) && !confere(String(valor), c.mascara)) {
      erros[c.id] = `Preencha no formato ${c.mascara}.`;
      continue;
    }
    if (c.tipo === "tabela" && Array.isArray(valor)) {
      valor.some((linha: Record<string, unknown>, n: number) => {
        const faltando = c.colunas.find((col) => col.obrigatorio && vazio(linha[col.id]));
        if (faltando) erros[c.id] = `Linha ${n + 1}: preencha “${faltando.rotulo}”.`;
        return Boolean(faltando);
      });
    }
  }
  return erros;
}

/** Campos citados numa condição. */
export function camposCitados(c: Condicao | null | undefined): string[] {
  if (!c) return [];
  if ("e" in c) return c.e.flatMap(camposCitados);
  if ("ou" in c) return c.ou.flatMap(camposCitados);
  if ("nao" in c) return camposCitados(c.nao);
  return [c.campo];
}

/** Primeira regra de valor automático cuja condição bate (ou nenhuma). */
export const regraQueBate = (c: Campo, r: Respostas) => (c.valoresPorCondicao ?? []).find((x) => avaliar(x.se, r));

/**
 * Depois que `mudou` mudou, dá aos componentes com "valor por condição" que dependem dele
 * o valor da primeira regra que bater (ou limpa, se nenhuma bater). Repete em cadeia.
 */
export function aplicarValores(campos: Campo[], r: Respostas, mudou: string[]): Respostas {
  const novo = { ...r };
  let fila = [...mudou];
  for (let volta = 0; fila.length && volta < 10; volta++) {
    const agora = new Set(fila);
    fila = [];
    for (const c of campos) {
      const regras = c.valoresPorCondicao ?? [];
      if (!regras.length || !regras.some((x) => camposCitados(x.se).some((id) => agora.has(id)))) continue;
      const regra = regraQueBate(c, novo);
      const valor = regra ? regra.valor : null;
      if (novo[c.id] !== valor) {
        novo[c.id] = valor;
        fila.push(c.id);
      }
    }
  }
  return novo;
}

export { vazio };
