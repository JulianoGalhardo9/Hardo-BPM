import { Link2 } from "lucide-react";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/sobreposicoes";
import { cn } from "@/lib/utils";

const NENHUM = "__nenhum__";

/** Liga cada parâmetro da procedure a um campo do formulário ou valor do sistema. */
export function LigacaoParametros({ parametros, ligados, opcoes, aoMudar, semTitulo = false }: {
  parametros: string[];
  ligados: Record<string, string>;
  opcoes: { valor: string; rotulo: string }[];
  aoMudar: (l: Record<string, string>) => void;
  semTitulo?: boolean;
}) {
  if (!parametros.length) return <p className="text-xs text-muted-foreground">Esta procedure não tem parâmetros.</p>;
  return (
    <div className="flex flex-col gap-2">
      {!semTitulo && (
        <span className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
          <Link2 className="size-3.5" /> Parâmetros
        </span>
      )}
      {parametros.map((param) => (
        <div key={param} className="grid grid-cols-[minmax(84px,auto)_1fr] items-center gap-2">
          <code className="truncate rounded-md bg-muted px-2 py-1 text-[11px] text-muted-foreground">{param}</code>
          <Select value={ligados[param] ?? NENHUM} onValueChange={(v) => {
            const novo = { ...ligados };
            if (v === NENHUM) delete novo[param];
            else novo[param] = v;
            aoMudar(novo);
          }}>
            <SelectTrigger className={cn("h-8 text-[13px]", !ligados[param] && "border-destructive/60")}>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value={NENHUM}>— não ligado —</SelectItem>
              {opcoes.map((o) => <SelectItem key={o.valor} value={o.valor}>{o.rotulo}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      ))}
    </div>
  );
}
