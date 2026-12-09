import { cn } from "@/lib/utils";

/** Marca do sistema: o ícone da Hardo (arquivos originais em `hardo-logo/`). */
export function Marca({ compacta = false, className }: { compacta?: boolean; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-2.5", className)}>
      <img src="/icone.svg" alt={compacta ? "Hardo BPM" : ""} className="size-8 shrink-0 rounded-lg shadow-sm" />
      {!compacta && <span className="text-[17px] font-semibold tracking-tight text-foreground">Hardo BPM</span>}
    </span>
  );
}
