/* Escolhas personalizadas: seletor segmentado (filtros) e caixa de seleção múltipla com busca. */
import { motion } from "motion/react";
import { Check, ChevronsUpDown, X } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "./comando";
import { Popover, PopoverContent, PopoverTrigger } from "./sobreposicoes";

/** Botões lado a lado (um ativo), com o destaque deslizando entre eles. */
export function Segmentado<T extends string>({ opcoes, valor, aoMudar, rotulo }: {
  opcoes: { valor: T; rotulo: ReactNode; contagem?: number; perigo?: boolean }[]; // perigo: botão em vermelho
  valor: T;
  aoMudar: (v: T) => void;
  rotulo: string;
}) {
  const id = useId();
  return (
    <div role="radiogroup" aria-label={rotulo} className="inline-flex flex-wrap gap-1 bg-muted p-1 rounded-xl">
      {opcoes.map((o) => {
        const ativo = o.valor === valor;
        return (
          <button
            key={o.valor}
            type="button"
            role="radio"
            aria-checked={ativo}
            onClick={() => aoMudar(o.valor)}
            className={cn(
              "relative inline-flex h-8 items-center gap-2 px-3 text-[13px] font-medium transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40",
              o.perigo
                ? "text-red-600 hover:text-red-700"
                : ativo ? "text-foreground" : "text-muted-foreground hover:text-foreground",
            )}
          >
            {ativo && (
              <motion.span
                layoutId={`seg-${id}`}
                className={cn("absolute inset-0 shadow-sm ring-1 rounded-lg", o.perigo ? "bg-red-50 ring-red-200" : "bg-card ring-black/5")}
                transition={{ type: "spring", stiffness: 500, damping: 38 }}
              />
            )}
            <span className="relative">{o.rotulo}</span>
            {o.contagem !== undefined && (
              <span className={cn("relative text-xs tabular-nums", ativo ? "text-primary" : "text-muted-foreground/70")}>
                {o.contagem}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}

/** Seleção múltipla com busca, para listas longas (ex.: lojas). */
export function SelecaoMultipla({ opcoes, valores, aoMudar, placeholder, vazio = "Nada encontrado." }: {
  opcoes: { valor: string; rotulo: string; grupo?: string }[];
  valores: string[];
  aoMudar: (v: string[]) => void;
  placeholder: string;
  vazio?: string;
}) {
  const [aberto, setAberto] = useState(false);
  const grupos = [...new Set(opcoes.map((o) => o.grupo ?? ""))];
  const alternar = (v: string) => aoMudar(valores.includes(v) ? valores.filter((x) => x !== v) : [...valores, v]);
  const rotulo = (v: string) => opcoes.find((o) => o.valor === v)?.rotulo ?? v;

  return (
    <div className="flex flex-col gap-2">
      <Popover open={aberto} onOpenChange={setAberto}>
        <PopoverTrigger asChild>
          <button
            type="button"
            className="flex h-10 w-full items-center justify-between gap-2 rounded-lg border border-input bg-card px-3 shadow-xs hover:border-zinc-300 text-left text-[15px] text-muted-foreground outline-none transition-[border-color] focus-visible:border-primary"
          >
            {valores.length ? `${valores.length} selecionada${valores.length === 1 ? "" : "s"}` : placeholder}
            <ChevronsUpDown className="size-4 opacity-50" />
          </button>
        </PopoverTrigger>
        <PopoverContent className="w-(--radix-popover-trigger-width) min-w-72">
          <Command>
            <CommandInput placeholder="Buscar…" />
            <CommandList>
              <CommandEmpty>{vazio}</CommandEmpty>
              {grupos.map((g) => (
                <CommandGroup key={g} heading={g || undefined}>
                  {opcoes.filter((o) => (o.grupo ?? "") === g).map((o) => {
                    const marcado = valores.includes(o.valor);
                    return (
                      <CommandItem key={o.valor} value={`${o.rotulo} ${o.grupo ?? ""}`} onSelect={() => alternar(o.valor)}>
                        <span className={cn("flex size-4 items-center justify-center border rounded-[3px] transition-colors", marcado ? "border-primary bg-primary text-white" : "border-input")}>
                          {marcado && <Check className="!size-3 !text-white" strokeWidth={3} />}
                        </span>
                        {o.rotulo}
                      </CommandItem>
                    );
                  })}
                </CommandGroup>
              ))}
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
      {valores.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {valores.map((v) => (
            <motion.span
              key={v}
              layout
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              className="inline-flex items-center gap-1.5 bg-secondary text-secondary-foreground px-2 py-1 text-xs font-medium rounded-md"
            >
              {rotulo(v)}
              <button type="button" aria-label={`Remover ${rotulo(v)}`} onClick={() => alternar(v)} className="opacity-60 hover:opacity-100">
                <X className="size-3" />
              </button>
            </motion.span>
          ))}
        </div>
      )}
    </div>
  );
}
