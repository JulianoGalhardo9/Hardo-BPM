/* Campo "Área" do construtor: digita livre, mas sugere as áreas dos processos que já existem. */
import { Check, Plus } from "lucide-react";
import { useId, useMemo, useState, type KeyboardEvent } from "react";
import { Input } from "@/components/ui/basicos";
import { cn } from "@/lib/utils";

const normalizar = (s: string) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").trim().toLowerCase();

export function CampoArea({ id, valor, areas, aoMudar, placeholder, required }: {
  id: string;
  valor: string;
  /** Áreas já usadas nos processos (repetidas e vazias são ignoradas). */
  areas: string[];
  aoMudar: (v: string) => void;
  placeholder?: string;
  required?: boolean;
}) {
  const [aberto, setAberto] = useState(false);
  const [ativo, setAtivo] = useState(0);
  const idLista = useId();

  const unicas = useMemo(() => {
    const vistas = new Map<string, string>();
    for (const a of areas) if (a.trim() && !vistas.has(normalizar(a))) vistas.set(normalizar(a), a.trim());
    return [...vistas.values()].sort((a, b) => a.localeCompare(b, "pt-BR"));
  }, [areas]);
  const termo = normalizar(valor);
  // ao abrir com uma área já escolhida, mostra todas; enquanto digita, filtra
  const exata = unicas.some((a) => normalizar(a) === termo);
  const opcoes = exata || !termo ? unicas : unicas.filter((a) => normalizar(a).includes(termo));
  const mostrar = aberto && opcoes.length > 0;

  const escolher = (a: string) => {
    aoMudar(a);
    setAberto(false);
  };
  const teclas = (e: KeyboardEvent<HTMLInputElement>) => {
    if (!mostrar) {
      if (e.key === "ArrowDown") setAberto(true);
      return;
    }
    if (e.key === "ArrowDown") { e.preventDefault(); setAtivo((i) => Math.min(i + 1, opcoes.length - 1)); }
    else if (e.key === "ArrowUp") { e.preventDefault(); setAtivo((i) => Math.max(i - 1, 0)); }
    else if (e.key === "Enter") { e.preventDefault(); escolher(opcoes[ativo] ?? valor); }
    else if (e.key === "Escape") setAberto(false);
  };

  return (
    <div className="relative">
      <Input id={id} required={required} placeholder={placeholder} value={valor} autoComplete="off"
        role="combobox" aria-expanded={mostrar} aria-controls={idLista} aria-autocomplete="list"
        onChange={(e) => { aoMudar(e.target.value); setAberto(true); setAtivo(0); }}
        onFocus={() => { setAberto(true); setAtivo(0); }}
        onBlur={() => setAberto(false)}
        onKeyDown={teclas} />
      {mostrar && (
        <ul id={idLista} role="listbox"
          className="absolute top-[calc(100%+6px)] right-0 left-0 z-30 flex max-h-60 flex-col overflow-y-auto rounded-xl border border-border bg-card p-1 shadow-lg shadow-zinc-900/10 animate-in fade-in zoom-in-95 duration-100">
          {opcoes.map((a, i) => {
            const escolhida = normalizar(a) === termo;
            return (
              <li key={a} role="option" aria-selected={i === ativo}
                // mousedown: escolhe antes de o campo perder o foco e fechar a lista
                onMouseDown={(e) => { e.preventDefault(); escolher(a); }}
                onMouseEnter={() => setAtivo(i)}
                className={cn("flex cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-sm transition-colors",
                  i === ativo ? "bg-muted" : "", escolhida && "font-medium text-primary")}>
                <span className="min-w-0 flex-1 truncate">{a}</span>
                {escolhida && <Check className="size-3.5 shrink-0" />}
              </li>
            );
          })}
          {termo && !exata && (
            <li className="flex items-center gap-2 border-t border-border/70 px-2.5 pt-2 pb-1.5 text-xs text-muted-foreground">
              <Plus className="size-3.5" /> Área nova: “{valor.trim()}”
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
