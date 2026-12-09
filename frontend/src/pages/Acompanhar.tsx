import { motion } from "motion/react";
import { ChevronRight, Inbox } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, type PedidoResumo } from "../api";
import { Skeleton } from "@/components/ui/basicos";
import { Segmentado } from "@/components/ui/escolhas";
import { cn } from "@/lib/utils";
import { quando } from "./formatos";
import { CabecalhoPagina, SeloProtocolo, SeloSigla, SeloStatus, SeloTeste, Vazio } from "./visual";

type Filtro = "abertos" | "encerrados" | "todos";
const ABERTO = new Set(["em_andamento"]);

export default function Acompanhar() {
  const [pedidos, setPedidos] = useState<PedidoResumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [filtro, setFiltro] = useState<Filtro>("todos");

  useEffect(() => {
    api.meusPedidos().then(setPedidos).catch(() => setErro("Não foi possível carregar seus pedidos."));
  }, []);

  const passa = (p: PedidoResumo, f: Filtro) => f === "todos" || (f === "abertos") === ABERTO.has(p.status);
  const visiveis = useMemo(
    () => [...(pedidos ?? [])].filter((p) => passa(p, filtro)).sort((a, b) => b.criada_em.localeCompare(a.criada_em)),
    [pedidos, filtro],
  );
  const contagem = (f: Filtro) => (pedidos ?? []).filter((p) => passa(p, f)).length;

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoPagina titulo="Acompanhar" subtitulo="Os pedidos que você abriu e em que pé está cada um." />

      {pedidos && pedidos.length > 0 && (
        <Segmentado<Filtro> rotulo="Filtrar pedidos" valor={filtro} aoMudar={setFiltro}
          opcoes={[
            { valor: "todos", rotulo: "Todos", contagem: contagem("todos") },
            { valor: "abertos", rotulo: "Em andamento", contagem: contagem("abertos") },
            { valor: "encerrados", rotulo: "Encerrados", contagem: contagem("encerrados") },
          ]} />
      )}

      {erro && <p className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{erro}</p>}

      {pedidos === null && !erro && (
        <div className="flex flex-col gap-3">
          {[0, 1, 2].map((i) => <Skeleton key={i} className="h-28 rounded-xl" />)}
        </div>
      )}

      {pedidos && pedidos.length === 0 && (
        <Vazio icone={Inbox} titulo="Você ainda não abriu nenhum pedido.">
          <Link to="/processos" className="font-medium text-primary hover:underline">Escolher um processo</Link>
        </Vazio>
      )}

      <div className="flex flex-col gap-3">
        {visiveis.map((p, i) => (
          <motion.div key={p.protocolo} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0, transition: { delay: Math.min(i * 0.03, 0.3) } }}>
            <Link to={`/pedidos/${p.protocolo}`}
              className="group flex flex-col gap-3 rounded-xl border border-border bg-card p-5 shadow-xs transition-all duration-200 hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-[0_12px_28px_-16px_rgba(79,70,229,0.45)]">
              <div className="flex items-center justify-between gap-3">
                <div className="flex min-w-0 items-center gap-2.5">
                  <SeloSigla>{p.processo}</SeloSigla>
                  <strong className="truncate text-[15px]">{p.nome_processo}</strong>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <SeloProtocolo>{p.protocolo}</SeloProtocolo>
                  {p.teste && <SeloTeste />}
                  <ChevronRight className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
                </div>
              </div>
              <div className="flex gap-1" aria-label={`${p.etapas_feitas} de ${p.etapas_total} etapas concluídas`}>
                {Array.from({ length: p.etapas_total }, (_, j) => (
                  <span key={j} className={cn("h-1.5 flex-1 rounded-full",
                    j < p.etapas_feitas ? (p.status === "cancelada" ? "bg-zinc-300" : p.status === "reprovada" ? "bg-red-400" : "bg-primary")
                      : j === p.etapas_feitas && p.status === "em_andamento" ? "animate-pulse bg-primary/40" : "bg-muted")} />
                ))}
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <SeloStatus status={p.status}>{p.situacao}</SeloStatus>
                <span className="text-xs text-muted-foreground">aberto em {quando(p.criada_em)}</span>
              </div>
            </Link>
          </motion.div>
        ))}
      </div>
    </div>
  );
}
