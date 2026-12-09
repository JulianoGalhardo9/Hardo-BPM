const dataHora = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });
const dia = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit" });

export const quando = (iso: string | null) => (iso ? dataHora.format(new Date(iso)) : "");

/** "2026-12-08" (data sem hora, vinda da API) -> "08/12" sem cair no fuso. */
export function diaMes(isoData: string | null) {
  if (!isoData) return "";
  const [a, m, d] = isoData.split("-").map(Number);
  return dia.format(new Date(a, m - 1, d));
}

export function prazoTexto(prazo: string | null, atrasada: boolean, venceHoje: boolean) {
  if (!prazo) return { texto: "Sem prazo", classe: "prazo" };
  if (atrasada) {
    const [a, m, d] = prazo.split("-").map(Number);
    const dias = Math.round((Date.now() - new Date(a, m - 1, d).getTime()) / 86_400_000);
    return { texto: `Atrasada ${dias} dia${dias === 1 ? "" : "s"}`, classe: "prazo prazo-atrasado" };
  }
  if (venceHoje) return { texto: "Vence hoje", classe: "prazo prazo-hoje" };
  return { texto: `Até ${diaMes(prazo)}`, classe: "prazo" };
}
