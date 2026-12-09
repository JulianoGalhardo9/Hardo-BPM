/* Peças visuais das telas do Workspace: cabeçalho da página, selo de status e estado vazio. */
import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";
import type { StatusPedido } from "@/api";
import { cn } from "@/lib/utils";

const COR_STATUS: Record<StatusPedido, string> = {
  em_andamento: "bg-indigo-50 text-indigo-700 ring-indigo-200",
  concluida: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  reprovada: "bg-red-50 text-red-700 ring-red-200",
  erro_automacao: "bg-amber-50 text-amber-800 ring-amber-200",
  cancelada: "bg-zinc-100 text-zinc-600 ring-zinc-200",
};

/** A situação do pedido numa pílula colorida pelo status. */
export function SeloStatus({ status, children, className }: { status: StatusPedido; children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex max-w-full items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium ring-1", COR_STATUS[status], className)}>
      <span className="size-1.5 shrink-0 rounded-full bg-current opacity-70" aria-hidden="true" />
      <span className="truncate">{children}</span>
    </span>
  );
}

/** Sigla do processo (ex.: FIN.01) em destaque. */
export function SeloSigla({ children }: { children: ReactNode }) {
  return <span className="selo-sigla">{children}</span>;
}

/** Protocolo do pedido em destaque. */
export function SeloProtocolo({ children, grande = false }: { children: ReactNode; grande?: boolean }) {
  return <span className={cn("selo-protocolo", grande && "h-9 px-3.5 text-lg font-normal")}>#{children}</span>;
}

/** Pedido de teste da versão em homologação (some na tela de produção). */
export function SeloTeste() {
  return (
    <span title="Pedido de teste da versão em homologação"
      className="inline-flex items-center rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700 ring-1 ring-amber-200">
      Teste
    </span>
  );
}

export function CabecalhoPagina({ titulo, subtitulo, acoes }: { titulo: ReactNode; subtitulo?: ReactNode; acoes?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div className="flex min-w-0 flex-col gap-1">
        <h1 className="text-3xl font-semibold tracking-tight md:text-4xl">{titulo}</h1>
        {subtitulo && <p className="text-sm text-muted-foreground">{subtitulo}</p>}
      </div>
      {acoes}
    </div>
  );
}

export function Vazio({ icone: Icone, titulo, children }: { icone: LucideIcon; titulo: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border bg-card/50 px-6 py-14 text-center">
      <span className="flex size-12 items-center justify-center rounded-full bg-muted text-muted-foreground">
        <Icone className="size-6" />
      </span>
      <div className="flex flex-col gap-1">
        <p className="font-medium">{titulo}</p>
        {children && <p className="text-sm text-muted-foreground">{children}</p>}
      </div>
    </div>
  );
}

/** Versão em homologação (só os admins veem): pedidos dela são de teste. */
/** A versão que está no ar (produção) e, para os admins, a que está em homologação. */
export function SelosVersao({ producao, homologacao }: { producao?: string | null; homologacao?: string | null }) {
  return (
    <>
      {producao && (
        <span title="Versão publicada em produção: é a que as pessoas usam."
          className="inline-flex items-center gap-1 rounded-md bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700 ring-1 ring-emerald-200">
          Produção · v{producao}
        </span>
      )}
      {homologacao && <SeloHomologacao rotulo={homologacao} />}
    </>
  );
}

export function SeloHomologacao({ rotulo }: { rotulo: string }) {
  return (
    <span title="Versão em homologação: só os admins veem; os pedidos são de teste."
      className="inline-flex items-center gap-1 rounded-md bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800 ring-1 ring-amber-200">
      Em homologação · v{rotulo}
    </span>
  );
}
