import { motion } from "motion/react";
import { CalendarClock, ChevronRight, CircleCheckBig, Hand, LoaderCircle, UserCheck, Users } from "lucide-react";
import { useEffect, useState, type MouseEvent } from "react";
import { Link } from "react-router-dom";
import { api, type TarefaResumo } from "../api";
import { toast } from "@/components/ui/avisos";
import { Skeleton } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { prazoTexto, quando } from "./formatos";
import { CabecalhoPagina, SeloProtocolo, SeloSigla, SeloTeste, Vazio } from "./visual";

/** Outra pessoa da função pegou: só para ver com quem está. */
const deOutra = (t: TarefaResumo) => Boolean(t.pegada_por) && !t.pegada_por_mim;

export default function MinhasTarefas() {
  const [tarefas, setTarefas] = useState<TarefaResumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [pegando, setPegando] = useState<number | null>(null);

  const carregar = () =>
    api.minhasTarefas().then(setTarefas).catch(() => setErro("Não foi possível carregar as pendências."));

  useEffect(() => {
    void carregar();
    window.addEventListener("bpm:tarefas-mudaram", carregar); // chegou tarefa nova pelo sino
    return () => window.removeEventListener("bpm:tarefas-mudaram", carregar);
  }, []);

  const pegar = async (e: MouseEvent, t: TarefaResumo) => {
    e.preventDefault(); // o botão fica dentro do cartão, que é um link
    e.stopPropagation();
    setPegando(t.id);
    try {
      await api.pegarTarefa(t.id, t.versao);
      toast.success(`#${t.protocolo} está com você. As outras pessoas da função veem que você pegou.`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setPegando(null);
      await carregar();
      window.dispatchEvent(new Event("bpm:tarefas-mudaram"));
    }
  };

  const comigo = tarefas?.filter((t) => !deOutra(t)) ?? [];
  const comOutras = tarefas?.filter(deOutra) ?? [];
  const atrasadas = comigo.filter((t) => t.atrasada).length;

  const cartao = (t: TarefaResumo, i: number) => {
    const prazo = prazoTexto(t.prazo, t.atrasada, t.vence_hoje);
    const outra = deOutra(t);
    const livre = t.compartilhada && !t.pegada_por;
    return (
      <motion.div key={t.id} layout initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0, transition: { delay: Math.min(i * 0.03, 0.3) } }}>
        <Link to={`/tarefas/${t.protocolo}`}
          className={cn(
            "group relative flex items-center gap-4 overflow-hidden rounded-xl border border-border bg-card p-5 pl-6 shadow-xs transition-all duration-200",
            outra
              ? "bg-muted/40 hover:border-border hover:bg-muted/60"
              : "hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-[0_12px_28px_-16px_rgba(79,70,229,0.45)]",
          )}>
          <span aria-hidden="true" className={cn("absolute inset-y-0 left-0 w-1",
            outra ? "bg-zinc-300" : t.atrasada ? "bg-red-500" : t.vence_hoje ? "bg-amber-400" : "bg-primary/30")} />
          <div className={cn("flex min-w-0 flex-1 flex-col gap-1.5", outra && "opacity-70")}>
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <SeloSigla>{t.processo}</SeloSigla>
              <strong className="truncate text-[15px]">{t.titulo}</strong>
              {t.pegada_por_mim && (
                <span className="inline-flex items-center gap-1 rounded-full bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">
                  <UserCheck className="size-3" /> Você pegou
                </span>
              )}
              {livre && (
                <span className="inline-flex items-center gap-1 rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
                  <Users className="size-3" /> Da função
                </span>
              )}
            </div>
            <span className="truncate text-sm text-muted-foreground">
              {t.nome_processo} · aberto por {t.solicitante} em {quando(t.criada_em)}
            </span>
            {outra && (
              <span className="inline-flex w-fit items-center gap-1.5 text-sm font-medium text-foreground">
                <Hand className="size-3.5 text-muted-foreground" />
                {t.pegada_por} pegou{t.pegada_em ? ` em ${quando(t.pegada_em)}` : ""}
              </span>
            )}
          </div>
          <div className="flex shrink-0 flex-col items-end gap-2">
            <SeloProtocolo>{t.protocolo}</SeloProtocolo>
            {t.teste && <SeloTeste />}
            {livre && (
              <Button size="sm" disabled={pegando !== null} onClick={(e) => void pegar(e, t)}>
                {pegando === t.id ? <LoaderCircle className="animate-spin" /> : <Hand />} Pegar para mim
              </Button>
            )}
            <span className={cn("inline-flex items-center gap-1 text-xs font-medium",
              !outra && t.atrasada ? "text-red-600" : !outra && t.vence_hoje ? "text-amber-700" : "text-muted-foreground")}>
              <CalendarClock className="size-3.5" /> {prazo.texto}
            </span>
          </div>
          <ChevronRight className="size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
        </Link>
      </motion.div>
    );
  };

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoPagina
        titulo="Pendências"
        subtitulo={
          comigo.length > 0
            ? `${comigo.length} tarefa${comigo.length === 1 ? "" : "s"} com você${atrasadas ? ` · ${atrasadas} atrasada${atrasadas === 1 ? "" : "s"}` : ""}`
            : "As tarefas que estão com você, as atrasadas primeiro."
        }
      />

      {erro && <p className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{erro}</p>}

      {tarefas === null && !erro && (
        <div className="flex flex-col gap-3">
          {[0, 1, 2].map((i) => <Skeleton key={i} className="h-24 rounded-xl" />)}
        </div>
      )}

      {tarefas && comigo.length === 0 && (
        <Vazio icone={CircleCheckBig} titulo="Nenhuma pendência com você agora.">
          Quando chegar uma tarefa, ela aparece aqui e no sino de avisos.
        </Vazio>
      )}

      <div className="flex flex-col gap-3">{comigo.map(cartao)}</div>

      {comOutras.length > 0 && (
        <section className="flex flex-col gap-3" aria-labelledby="com-outras">
          <div className="flex flex-col gap-0.5">
            <h2 id="com-outras" className="text-base font-semibold">Com outras pessoas da função</h2>
            <p className="text-sm text-muted-foreground">Alguém já pegou. Se a pessoa devolver, a tarefa volta para você e chega um aviso no sino.</p>
          </div>
          {comOutras.map(cartao)}
        </section>
      )}
    </div>
  );
}
