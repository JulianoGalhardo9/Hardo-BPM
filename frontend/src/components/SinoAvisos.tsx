/* Sino de avisos: tarefas novas, pedidos cancelados e o que acontece no histórico dos pedidos
   da pessoa; avisa na hora quando chega algo. */
import { Bell, ClipboardCheck, History, Rocket, Trash2, XCircle } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type Aviso } from "@/api";
import { toast } from "@/components/ui/avisos";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/sobreposicoes";
import { cn } from "@/lib/utils";

const INTERVALO_MS = 15_000;
/** Ícone e cores de cada tipo de aviso. */
function Icone({ tipo, className }: { tipo: string; className?: string }) {
  if (tipo === "tarefa") return <ClipboardCheck className={className} />;
  if (tipo === "historico") return <History className={className} />;
  if (tipo === "publicacao") return <Rocket className={className} />;
  return <XCircle className={className} />;
}
const COR: Record<string, string> = {
  tarefa: "bg-primary/10 text-primary", historico: "bg-zinc-100 text-zinc-600", publicacao: "bg-amber-50 text-amber-700",
};
const COR_TOAST: Record<string, string> = { tarefa: "text-primary", historico: "text-zinc-600", publicacao: "text-amber-700" };

const hora = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });

export function SinoAvisos({ lado = "bottom" }: { lado?: "bottom" | "right" }) {
  const [avisos, setAvisos] = useState<Aviso[]>([]);
  const [naoLidos, setNaoLidos] = useState(0);
  const [aberto, setAberto] = useState(false);
  const ultimoVisto = useRef<number | null>(null); // maior id já conhecido (null = ainda não carregou)
  const navegar = useNavigate();

  // tarefa nova abre em Pendências (onde se decide); publicação, na aba Publicar do processo
  // (o aviso guarda o código do processo no lugar do protocolo); o resto, só para acompanhar
  const abrirPedido = useCallback((protocolo: string, tipo?: string) => {
    setAberto(false);
    navegar(tipo === "tarefa" ? `/tarefas/${protocolo}`
      : tipo === "publicacao" ? `/admin/construtor/${encodeURIComponent(protocolo)}?aba=publicar`
        : `/pedidos/${protocolo}`);
  }, [navegar]);

  const atualizar = useCallback(async () => {
    try {
      const r = await api.avisos();
      const maior = Math.max(0, ...r.avisos.map((a) => a.id));
      if (ultimoVisto.current !== null) {
        const novos = r.avisos.filter((a) => a.id > (ultimoVisto.current ?? 0) && !a.lido);
        for (const a of novos.reverse()) {
          toast(a.titulo, {
            description: a.texto,
            icon: <Icone tipo={a.tipo} className={cn("size-4", COR_TOAST[a.tipo] ?? "text-destructive")} />,
            action: { label: "Abrir", onClick: () => abrirPedido(a.protocolo, a.tipo) },
            duration: 8000,
          });
        }
        if (novos.length) window.dispatchEvent(new Event("bpm:tarefas-mudaram"));
      }
      ultimoVisto.current = Math.max(maior, ultimoVisto.current ?? 0);
      setAvisos(r.avisos);
      setNaoLidos(r.nao_lidos);
    } catch {
      /* sem conexão: tenta de novo no próximo ciclo */
    }
  }, [abrirPedido]);

  useEffect(() => {
    void atualizar();
    const t = window.setInterval(() => void atualizar(), INTERVALO_MS);
    window.addEventListener("bpm:tarefas-mudaram", atualizar);
    return () => {
      window.clearInterval(t);
      window.removeEventListener("bpm:tarefas-mudaram", atualizar);
    };
  }, [atualizar]);

  const mudarAberto = (v: boolean) => {
    setAberto(v);
    if (v && naoLidos > 0) {
      setNaoLidos(0);
      api.marcarAvisosLidos().catch(() => undefined);
    } else if (!v) {
      setAvisos((l) => l.map((a) => ({ ...a, lido: true })));
    }
  };

  const limpar = async () => {
    try {
      await api.limparAvisos();
      setAvisos([]);
      setNaoLidos(0);
    } catch {
      toast.error("Não deu para limpar os avisos.");
    }
  };

  return (
    <Popover open={aberto} onOpenChange={mudarAberto}>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label={naoLidos ? `Avisos: ${naoLidos} novo${naoLidos === 1 ? "" : "s"}` : "Avisos"}
          className="relative inline-flex size-9 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          <Bell className={cn("size-[18px]", naoLidos > 0 && "text-foreground")} />
          {naoLidos > 0 && (
            <span className="absolute -top-0.5 -right-0.5 flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-primary px-1 text-[10px] font-bold text-white ring-2 ring-card">
              {naoLidos > 9 ? "9+" : naoLidos}
            </span>
          )}
        </button>
      </PopoverTrigger>
      <PopoverContent side={lado} align={lado === "right" ? "start" : "end"} className="w-80">
        <div className="flex items-center justify-between border-b border-border px-4 py-3">
          <span className="text-sm font-semibold">Avisos</span>
          {avisos.length > 0 && (
            <button type="button" onClick={() => void limpar()}
              className="inline-flex items-center gap-1.5 rounded-md px-2 py-1 text-xs font-medium text-muted-foreground transition-colors hover:bg-muted hover:text-foreground">
              <Trash2 className="size-3.5" /> Limpar
            </button>
          )}
        </div>
        {avisos.length === 0 ? (
          <div className="flex flex-col items-center gap-2 px-4 py-8 text-center text-sm text-muted-foreground">
            <Bell className="size-6 opacity-40" />
            Nenhum aviso por enquanto.
          </div>
        ) : (
          <ul className="max-h-96 overflow-y-auto py-1">
            {avisos.map((a) => (
              <li key={a.id}>
                <button
                  type="button"
                  onClick={() => abrirPedido(a.protocolo, a.tipo)}
                  className={cn("flex w-full gap-3 px-4 py-2.5 text-left transition-colors hover:bg-muted", !a.lido && "bg-primary/[0.04]")}
                >
                  <span className={cn("mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full",
                    COR[a.tipo] ?? "bg-destructive/10 text-destructive")}>
                    <Icone tipo={a.tipo} className="size-3.5" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="flex items-center gap-2">
                      <span className="truncate text-sm font-medium">{a.titulo}</span>
                      {!a.lido && <span className="size-1.5 shrink-0 rounded-full bg-primary" aria-label="novo" />}
                    </span>
                    <span className="block truncate text-xs text-muted-foreground">{a.texto}</span>
                    <span className="block text-[11px] text-muted-foreground/80">{hora.format(new Date(a.em))}</span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </PopoverContent>
    </Popover>
  );
}
