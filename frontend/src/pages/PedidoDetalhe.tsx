import { motion } from "motion/react";
import {
  ArrowLeft,
  Ban,
  Check,
  CircleAlert,
  CircleCheck,
  Clock,
  Cog,
  Download,
  ExternalLink,
  FileText,
  Hand,
  ImageIcon,
  LoaderCircle,
  MessageSquare,
  Send,
  ThumbsDown,
  ThumbsUp,
  Undo2,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api, enderecoAnexo, ErrosDeCampo, type AnexoPedido, type Campo, type Pedido } from "../api";
import CampoFormulario from "../formulario/CampoFormulario";
import { aplicarValores, errosDoPasso, visivel, type Respostas } from "../formulario/condicoes";
import { Card, Label, Skeleton, Textarea } from "@/components/ui/basicos";
import { toast } from "@/components/ui/avisos";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent } from "@/components/ui/sobreposicoes";
import { Confirmacao } from "@/components/Confirmacao";
import { cn } from "@/lib/utils";
import { diaMes, quando } from "./formatos";
import { SeloProtocolo, SeloSigla, SeloStatus, SeloTeste } from "./visual";

type Estado = Pedido["etapas"][number]["estado"];

export const ESTADO: Record<Estado, { rotulo: string; icone: LucideIcon; bola: string }> = {
  feito: { rotulo: "Concluída", icone: Check, bola: "bg-primary text-white" },
  atual: { rotulo: "Em andamento", icone: Clock, bola: "bg-white text-primary ring-2 ring-primary" },
  pendente: { rotulo: "A seguir", icone: Clock, bola: "bg-muted text-muted-foreground" },
  cancelado: { rotulo: "Não executada", icone: X, bola: "bg-zinc-100 text-zinc-400" },
  erro: { rotulo: "Erro", icone: CircleAlert, bola: "bg-amber-100 text-amber-700" },
};

export const EVENTO: Record<string, { icone: LucideIcon; cor: string }> = {
  enviado: { icone: Send, cor: "bg-primary/10 text-primary" },
  tarefa: { icone: Clock, cor: "bg-muted text-muted-foreground" },
  aprovado: { icone: ThumbsUp, cor: "bg-emerald-50 text-emerald-600" },
  reprovado: { icone: ThumbsDown, cor: "bg-red-50 text-red-600" },
  automacao: { icone: Cog, cor: "bg-muted text-muted-foreground" },
  erro: { icone: CircleAlert, cor: "bg-amber-50 text-amber-700" },
  concluido: { icone: CircleCheck, cor: "bg-emerald-50 text-emerald-600" },
  cancelado: { icone: Ban, cor: "bg-zinc-100 text-zinc-600" },
  encerrado: { icone: Ban, cor: "bg-zinc-100 text-zinc-600" },
  comentario: { icone: MessageSquare, cor: "bg-indigo-50 text-indigo-600" },
  pegou: { icone: Hand, cor: "bg-primary/10 text-primary" },
  devolveu: { icone: Undo2, cor: "bg-muted text-muted-foreground" },
  vencido: { icone: Clock, cor: "bg-amber-50 text-amber-700" },
  subprocesso: { icone: ExternalLink, cor: "bg-indigo-50 text-indigo-600" },
};

// ---------------- pegar para mim (tarefa de função com várias pessoas) ----------------

/** A tarefa cai para várias pessoas: uma pega para si e as outras veem com quem está. */
function PegarTarefa({ pedido, aoMudar }: { pedido: Pedido; aoMudar: (p: Pedido) => void }) {
  const tarefa = pedido.minha_tarefa!;
  const [ocupado, setOcupado] = useState(false);
  const pegar = async () => {
    setOcupado(true);
    try {
      aoMudar(await api.pegarTarefa(tarefa.id, tarefa.versao));
      toast.success("A tarefa está com você. As outras pessoas da função veem que você pegou.");
    } catch (e) {
      toast.error((e as Error).message);
      aoMudar(await api.pedido(pedido.protocolo));
    } finally {
      setOcupado(false);
      window.dispatchEvent(new Event("bpm:tarefas-mudaram"));
    }
  };
  return (
    <motion.section initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} aria-labelledby="titulo-pegar"
      className="flex flex-wrap items-center gap-4 rounded-xl border-2 border-dashed border-primary/30 bg-primary/[0.03] p-6">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
        <Users className="size-4" />
      </span>
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <p className="text-xs font-semibold tracking-wider text-primary uppercase">Com a sua função</p>
        <h2 id="titulo-pegar" className="text-xl font-semibold">{tarefa.titulo}</h2>
        <p className="text-sm text-muted-foreground">
          Esta tarefa está com várias pessoas. Pegue para você para decidir: as outras passam a ver que está com você.
        </p>
      </div>
      <Button disabled={ocupado} onClick={() => void pegar()}>
        {ocupado ? <LoaderCircle className="animate-spin" /> : <Hand />} Pegar para mim
      </Button>
    </motion.section>
  );
}

/** Outra pessoa pegou: só mostra com quem está. */
function PegadaPorOutra({ tarefa }: { tarefa: NonNullable<Pedido["minha_tarefa"]> }) {
  return (
    <section className="flex items-center gap-3 rounded-xl border border-border bg-muted/40 px-5 py-4 text-sm">
      <Hand className="size-5 shrink-0 text-muted-foreground" />
      <span className="flex-1">
        <strong className="font-semibold">{tarefa.pegada_por}</strong> pegou <strong className="font-semibold">{tarefa.titulo}</strong>
        {tarefa.pegada_em ? ` em ${quando(tarefa.pegada_em)}` : ""}. Só quem pegou decide; se a pessoa devolver, a tarefa volta para você.
      </span>
    </section>
  );
}

/** Admin: libera para a função uma tarefa que outra pessoa pegou (ex.: a pessoa saiu de férias). */
function LiberarTarefa({ pedido, aoMudar }: { pedido: Pedido; aoMudar: (p: Pedido) => void }) {
  const tarefa = pedido.liberar!;
  const [confirmar, setConfirmar] = useState(false);
  const [ocupado, setOcupado] = useState(false);
  const liberar = async () => {
    setOcupado(true);
    try {
      aoMudar(await api.devolverTarefa(tarefa.id, tarefa.versao));
      toast.success("Tarefa liberada: voltou para todas as pessoas da função.");
      setConfirmar(false);
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setOcupado(false);
    }
  };
  return (
    <section className="flex flex-wrap items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 px-5 py-3 text-sm text-amber-950">
      <Hand className="size-5 shrink-0 text-amber-600" />
      <span className="flex-1">
        <strong className="font-semibold">{tarefa.pegada_por}</strong> pegou <strong className="font-semibold">{tarefa.titulo}</strong>
        {tarefa.pegada_em ? ` em ${quando(tarefa.pegada_em)}` : ""}.
      </span>
      <Button size="sm" variant="outline" onClick={() => setConfirmar(true)}><Undo2 /> Liberar para a função</Button>
      <Confirmacao aberto={confirmar} titulo="Liberar a tarefa?" perigo={false}
        texto={`A tarefa sai de ${tarefa.pegada_por} e volta para todas as pessoas da função. ${tarefa.pegada_por} recebe um aviso.`}
        botao="Liberar" ocupado={ocupado} aoConfirmar={() => void liberar()} aoFechar={() => setConfirmar(false)} />
    </section>
  );
}

// ---------------- decisão (quando a etapa está com a pessoa) ----------------

function Decisao({ pedido, aoDecidir, aoDevolver }: {
  pedido: Pedido;
  aoDecidir: (p: Pedido) => void;
  aoDevolver: (p: Pedido) => void;
}) {
  const tarefa = pedido.minha_tarefa!;
  const [observacao, setObservacao] = useState("");
  const [erro, setErro] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);
  const [devolvendo, setDevolvendo] = useState(false);
  const aprovacao = tarefa.tipo === "aprovacao";
  // campos que esta etapa pede (a parte desta pessoa); o resto do pedido aparece em Dados
  const secoes = (tarefa.formulario?.passos ?? []).flatMap((p) => p.secoes);
  const campos: Campo[] = secoes.flatMap((s) => s.campos);
  const [respostas, setRespostas] = useState<Respostas>(() => ({ ...(tarefa.valores ?? {}) }));
  const [errosCampo, setErrosCampo] = useState<Record<string, string>>({});

  const mudar = (id: string, valor: unknown, extras?: Record<string, unknown>) => {
    setRespostas((r) => {
      const novo = { ...r, [id]: valor };
      const campo = campos.find((c) => c.id === id);
      const mudaram = [id];
      if (campo?.lista && extras) {
        for (const [coluna, destino] of Object.entries(campo.lista.preenche)) {
          if (!destino) continue;
          novo[destino] = extras[coluna] ?? "";
          mudaram.push(destino);
        }
      }
      return aplicarValores(campos, novo, mudaram);
    });
    setErrosCampo(({ [id]: _removido, ...resto }) => resto);
  };

  const devolver = async () => {
    setEnviando(true);
    try {
      aoDevolver(await api.devolverTarefa(tarefa.id, tarefa.versao));
      toast.success("Você devolveu a tarefa. Ela voltou para as outras pessoas da função.");
      setDevolvendo(false);
      window.dispatchEvent(new Event("bpm:tarefas-mudaram"));
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  };

  const decidir = async (decisao: string) => {
    if (decisao === "reprovado" && !observacao.trim()) {
      setErro("Para reprovar, escreva o motivo na observação.");
      document.getElementById("observacao")?.focus();
      return;
    }
    if (decisao !== "reprovado") {
      const e = errosDoPasso(campos, respostas);
      setErrosCampo(e);
      if (Object.keys(e).length) {
        setErro("Preencha os campos marcados antes de seguir.");
        document.getElementById(`campo-${Object.keys(e)[0]}`)?.focus();
        return;
      }
    }
    setEnviando(true);
    setErro(null);
    try {
      const dados = Object.fromEntries(campos.map((c) => [c.id, respostas[c.id] ?? null]));
      aoDecidir(await api.decidir(tarefa.id, decisao, observacao, tarefa.versao, dados));
      window.dispatchEvent(new Event("bpm:tarefas-mudaram"));
    } catch (e) {
      if (e instanceof ErrosDeCampo) setErrosCampo(e.campos);
      setErro((e as Error).message);
    } finally {
      setEnviando(false);
    }
  };

  return (
    <motion.section initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} aria-labelledby="titulo-decisao"
      className="flex flex-col gap-4 rounded-xl border-2 border-primary/30 bg-primary/[0.03] p-6 shadow-xs">
      <div className="flex items-start gap-3">
        <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary text-white">
          <Clock className="size-4" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-xs font-semibold tracking-wider text-primary uppercase">
            {tarefa.pegada_por_mim ? `Você pegou${tarefa.pegada_em ? ` em ${quando(tarefa.pegada_em)}` : ""}` : "Está com você"}
          </p>
          <h2 id="titulo-decisao" className="text-xl font-semibold">{tarefa.titulo}</h2>
          {tarefa.prazo && <p className="text-sm text-muted-foreground">Prazo: {diaMes(tarefa.prazo)}</p>}
        </div>
        {tarefa.pegada_por_mim && (
          <Button variant="ghost" size="sm" disabled={enviando} onClick={() => setDevolvendo(true)}
            title="Devolve a tarefa para as outras pessoas da função">
            <Undo2 /> Devolver para a função
          </Button>
        )}
      </div>
      <Confirmacao aberto={devolvendo} titulo="Devolver a tarefa?" perigo={false}
        texto="A tarefa sai de você e volta para todas as pessoas da função, que recebem um aviso. Você pode pegá-la de novo depois, se ninguém pegar antes."
        botao="Devolver" ocupado={enviando} aoConfirmar={() => void devolver()} aoFechar={() => setDevolvendo(false)} />
      {secoes.map((secao, i) => {
        const visiveis = secao.campos.filter((c) => visivel(c, respostas));
        if (!visiveis.length) return null;
        return (
          <div key={i} className="flex flex-col gap-3 rounded-lg border border-border bg-card p-4">
            {secao.titulo && <h3 className="text-sm font-semibold">{secao.titulo}</h3>}
            <div className="grade-form">
              {visiveis.map((c) => (
                <CampoFormulario key={c.id} codigo={pedido.processo} campo={c} respostas={respostas}
                  erro={errosCampo[c.id]} aoMudar={mudar} />
              ))}
            </div>
          </div>
        );
      })}
      <div className="flex flex-col gap-2">
        <Label htmlFor="observacao">
          Observação {aprovacao && <span className="font-normal text-muted-foreground">(obrigatória para reprovar)</span>}
        </Label>
        <Textarea id="observacao" rows={3} value={observacao} onChange={(e) => setObservacao(e.target.value)}
          placeholder={aprovacao ? "Escreva um comentário ou o motivo da reprovação" : "Opcional"} aria-invalid={Boolean(erro)} />
      </div>
      {erro && <p role="alert" className="text-sm font-medium text-destructive">{erro}</p>}
      <div className="flex flex-wrap justify-end gap-2">
        {aprovacao ? (
          <>
            <Button variant="outline" disabled={enviando} onClick={() => decidir("reprovado")}
              className="border-red-200 text-red-700 hover:border-red-300 hover:bg-red-50">
              <ThumbsDown /> Reprovar
            </Button>
            <Button disabled={enviando} onClick={() => decidir("aprovado")} className="bg-emerald-600 hover:bg-emerald-700">
              <ThumbsUp /> Aprovar
            </Button>
          </>
        ) : (
          <Button disabled={enviando} onClick={() => decidir("concluido")}><Check /> Concluir tarefa</Button>
        )}
      </div>
    </motion.section>
  );
}

// ---------------- página ----------------

/** `modo="tarefa"`: aberto pelas Pendências, com a decisão; senão, só para acompanhar. */
export default function PedidoDetalhe({ modo = "acompanhar" }: { modo?: "tarefa" | "acompanhar" }) {
  const { protocolo = "" } = useParams();
  const local = useLocation();
  const recemEnviado = Boolean((local.state as { enviado?: boolean } | null)?.enviado);
  const [pedido, setPedido] = useState<Pedido | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [comentario, setComentario] = useState("");
  const [decidido, setDecidido] = useState(false);
  const [cancelando, setCancelando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [ocupado, setOcupado] = useState(false);

  const carregar = useCallback(() => {
    api.pedido(protocolo).then(setPedido).catch(() => setErro("Pedido não encontrado."));
  }, [protocolo]);
  useEffect(carregar, [carregar]);

  if (erro) return <p className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{erro}</p>;
  if (!pedido) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-40 rounded-xl" />
        <Skeleton className="h-64 rounded-xl" />
      </div>
    );
  }

  const comentar = async (e: FormEvent) => {
    e.preventDefault();
    if (!comentario.trim()) return;
    setPedido(await api.comentar(pedido.protocolo, comentario.trim()));
    setComentario("");
  };

  const cancelar = async (e: FormEvent) => {
    e.preventDefault();
    setOcupado(true);
    try {
      setPedido(await api.cancelarPedido(pedido.protocolo, motivo.trim()));
      setCancelando(false);
      setMotivo("");
      toast.success(`Pedido #${pedido.protocolo} cancelado.`);
    } catch (err) {
      toast.error((err as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  const etapas = (
    <>
    {/* etapas ---------- */}
    <Card>
      <h2 className="text-lg font-semibold">Etapas</h2>
      <ol className="flex flex-col">
        {[
          { id: "_envio", titulo: "Solicitação enviada", estado: "feito" as Estado, legenda: `${pedido.solicitante} · ${quando(pedido.criada_em)}` },
          ...pedido.etapas.map((e) => ({
            id: e.id,
            titulo: e.titulo,
            estado: e.estado,
            legenda: [
              ESTADO[e.estado].rotulo,
              e.responsavel && e.tipo !== "fim" && !e.concluida_por ? e.responsavel : null,
              e.estado === "atual" && e.prazo ? `até ${diaMes(e.prazo)}` : null,
              e.concluida_por ? `por ${e.concluida_por} em ${quando(e.concluida_em)}` : null,
            ].filter(Boolean).join(" · "),
          })),
        ].map((e, i, todas) => {
          const est = ESTADO[e.estado];
          const Icone = est.icone;
          return (
            <li key={e.id} className="relative flex gap-4 pb-5 last:pb-0">
              {i < todas.length - 1 && (
                <span aria-hidden="true" className={cn("absolute top-8 bottom-0 left-[15px] w-0.5",
                  e.estado === "feito" ? "bg-primary/40" : "bg-border")} />
              )}
              <span className={cn("relative z-10 flex size-8 shrink-0 items-center justify-center rounded-full", est.bola)}>
                <Icone className="size-4" strokeWidth={2.5} />
              </span>
              <span className="flex min-w-0 flex-col pt-1">
                <strong className={cn("text-[15px] font-medium", e.estado === "cancelado" && "text-muted-foreground line-through decoration-zinc-300")}>{e.titulo}</strong>
                <span className="text-sm text-muted-foreground">{e.legenda}</span>
              </span>
            </li>
          );
        })}
      </ol>
    </Card>
    </>
  );
  const historico = (
    <>
    {/* histórico ---------- */}
    <Card>
      <h2 className="text-lg font-semibold">Histórico</h2>
      <form onSubmit={comentar} className="flex flex-col gap-2">
        <Label htmlFor="comentario" className="sr-only">Comentário</Label>
        <Textarea id="comentario" rows={2} placeholder="Escreva um comentário para quem está no pedido"
          value={comentario} onChange={(e) => setComentario(e.target.value)} />
        <Button type="submit" variant="outline" size="sm" className="self-end" disabled={!comentario.trim()}>
          <MessageSquare /> Comentar
        </Button>
      </form>
      <ul className="flex flex-col">
        {pedido.eventos.map((ev, i) => {
          const tipo = EVENTO[ev.tipo] ?? EVENTO.tarefa;
          const Icone = tipo.icone;
          return (
            <li key={i} className="flex gap-3 border-t border-border/70 py-3 first:border-t-0">
              <span className={cn("flex size-8 shrink-0 items-center justify-center rounded-full", tipo.cor)}>
                <Icone className="size-4" />
              </span>
              <div className="flex min-w-0 flex-col gap-0.5">
                <span className="text-sm font-medium">{ev.tipo === "comentario" ? `${ev.usuario} comentou` : ev.titulo}</span>
                <span className="text-xs text-muted-foreground">
                  {quando(ev.em)}{ev.usuario && ev.tipo !== "comentario" ? ` · por ${ev.usuario}` : ""}
                </span>
                {ev.detalhe && (
                  <p className="mt-1 rounded-lg bg-muted/60 px-3 py-2 text-sm whitespace-pre-wrap">{ev.detalhe}</p>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </Card>
    </>
  );
  const dados = (
    <>
    {/* dados ---------- */}
    <Card>
      <h2 className="text-lg font-semibold">Dados do pedido</h2>
      {pedido.dados.map((passo) => (
        <div key={passo.titulo} className="flex flex-col gap-3 border-t border-border/70 pt-4 first-of-type:border-t-0 first-of-type:pt-0">
          <h3 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">{passo.titulo}</h3>
          <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2">
            {passo.campos.map((c) => (
              <div key={c.rotulo} className={cn("flex min-w-0 flex-col gap-0.5", (c.linhas || c.anexos?.length) && "sm:col-span-2")}>
                <dt className="text-xs text-muted-foreground">{c.rotulo}</dt>
                {c.anexos?.length ? (
                  <dd><ListaAnexos anexos={c.anexos} /></dd>
                ) : c.linhas ? (
                  <dd className="overflow-x-auto rounded-lg border border-border">
                    <table className="w-full text-sm">
                      <thead className="bg-muted/50">
                        <tr>{Object.keys(c.linhas[0] ?? {}).map((k) => <th key={k} scope="col" className="px-3 py-2 text-left text-xs font-semibold text-muted-foreground">{k}</th>)}</tr>
                      </thead>
                      <tbody>
                        {c.linhas.map((l, i) => (
                          <tr key={i} className="border-t border-border/70">{Object.values(l).map((v, j) => <td key={j} className="px-3 py-2">{v}</td>)}</tr>
                        ))}
                      </tbody>
                    </table>
                  </dd>
                ) : (
                  <dd className="text-sm font-medium break-words">{c.valor}</dd>
                )}
              </div>
            ))}
          </dl>
        </div>
      ))}
    </Card>
    </>
  );

  return (
    <div className="flex flex-col gap-6">
      {/* ---------- cabeçalho ---------- */}
      <Card className="gap-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {modo === "tarefa"
            ? <Link to="/tarefas" className="voltar"><ArrowLeft aria-hidden="true" /> Pendências</Link>
            : <Link to="/acompanhar" className="voltar"><ArrowLeft aria-hidden="true" /> Acompanhar</Link>}
          {pedido.pode_cancelar && (
            <Button variant="outline" size="sm" onClick={() => setCancelando(true)}
              className="border-red-200 text-red-700 hover:border-red-300 hover:bg-red-50">
              <Ban /> Cancelar pedido
            </Button>
          )}
        </div>
        <div className="flex min-w-0 flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <SeloSigla>{pedido.processo}</SeloSigla>
              aberto por <strong className="font-medium text-foreground">{pedido.solicitante}</strong> em {quando(pedido.criada_em)}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
              <h1 className="text-3xl font-semibold tracking-tight">{pedido.nome_processo}</h1>
              <span className="inline-flex items-center gap-2">
                <span className="text-xs text-muted-foreground">Protocolo</span>
                <SeloProtocolo grande>{pedido.protocolo}</SeloProtocolo>
                {pedido.teste && <SeloTeste />}
              </span>
            </div>
            <SeloStatus status={pedido.status} className="self-start">{pedido.situacao}</SeloStatus>
        </div>
      </Card>

      {recemEnviado && !decidido && pedido.status !== "cancelada" && (
        <div role="status" className="flex items-center gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <CircleCheck className="size-5 shrink-0" />
          <span>Solicitação enviada. Você acompanha tudo por aqui ou em <Link to="/acompanhar" className="font-medium underline-offset-2 hover:underline">Acompanhar</Link>.</span>
        </div>
      )}
      {decidido && (
        <div role="status" className="flex items-center gap-3 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <CircleCheck className="size-5 shrink-0" />
          <span>Decisão registrada. <Link to="/tarefas" className="font-medium underline-offset-2 hover:underline">Voltar para Pendências</Link></span>
        </div>
      )}

      {pedido.status === "erro_automacao" && (
        <div role="alert" className="flex items-center gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          <CircleAlert className="size-5 shrink-0" />
          <strong className="font-semibold">Erro de automação · pedido encerrado sozinho</strong>
        </div>
      )}

      {modo === "tarefa" ? (
        // vindo de Pendências: primeiro os dados, depois as etapas e a decisão
        <>
          {dados}
          {etapas}
          {pedido.liberar && <LiberarTarefa pedido={pedido} aoMudar={setPedido} />}
          {pedido.minha_tarefa && (() => {
            const t = pedido.minha_tarefa;
            if (t.pegada_por && !t.pegada_por_mim) return <PegadaPorOutra tarefa={t} />;
            if (t.compartilhada && !t.pegada_por) return <PegarTarefa pedido={pedido} aoMudar={setPedido} />;
            return (
              <Decisao key={t.versao} pedido={pedido} aoDevolver={setPedido}
                aoDecidir={(p) => { setPedido(p); setDecidido(true); window.scrollTo({ top: 0 }); }} />
            );
          })()}
          {historico}
        </>
      ) : (
        // Acompanhar (e os outros caminhos): só para ver; aprovar e reprovar só em Pendências
        <>
          {pedido.liberar && <LiberarTarefa pedido={pedido} aoMudar={setPedido} />}
          {pedido.minha_tarefa && (pedido.minha_tarefa.pegada_por && !pedido.minha_tarefa.pegada_por_mim ? (
            <PegadaPorOutra tarefa={pedido.minha_tarefa} />
          ) : (
            <div role="status" className="flex flex-wrap items-center gap-3 rounded-xl border border-primary/30 bg-primary/5 px-4 py-3 text-sm">
              <Clock className="size-5 shrink-0 text-primary" />
              <span className="flex-1">
                <strong className="font-semibold">{pedido.minha_tarefa.titulo}</strong>{" "}
                {pedido.minha_tarefa.compartilhada && !pedido.minha_tarefa.pegada_por ? "está com a sua função." : "está com você."}
              </span>
              <Button asChild size="sm"><Link to={`/tarefas/${pedido.protocolo}`}>Abrir em Pendências</Link></Button>
            </div>
          ))}
          {etapas}
          <div className="grid items-start gap-6 lg:grid-cols-2">
            {historico}
            {dados}
          </div>
        </>
      )}

      {/* ---------- cancelar ---------- */}
      <Dialog open={cancelando} onOpenChange={setCancelando}>
        <DialogContent titulo={`Cancelar o pedido #${pedido.protocolo}?`} className="max-w-lg">
          <form onSubmit={cancelar} className="flex flex-col gap-4">
            <p className="-mt-1 text-sm text-muted-foreground">
              O pedido para aqui: as tarefas abertas saem da lista de quem estava com elas, e essas pessoas recebem um aviso. Não dá para desfazer.
            </p>
            <div className="flex flex-col gap-2">
              <Label htmlFor="motivo">Motivo do cancelamento</Label>
              <Textarea id="motivo" required autoFocus rows={3} maxLength={2000} placeholder="Ex.: abri por engano"
                value={motivo} onChange={(e) => setMotivo(e.target.value)} />
            </div>
            <div className="flex justify-end gap-2">
              <Button type="button" variant="ghost" onClick={() => setCancelando(false)}>Voltar</Button>
              <Button type="submit" variant="destructive" disabled={ocupado || !motivo.trim()}><Ban /> Cancelar pedido</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

const ehImagem = (a: AnexoPedido) => (a.tipo ?? "").startsWith("image/") || /\.(png|jpe?g|gif|webp)$/i.test(a.nome);

function tamanho(bytes: number) {
  if (!bytes) return "";
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

/** Anexos do pedido: imagens com miniatura (abrem ampliadas), PDFs abrem numa aba nova. */
function ListaAnexos({ anexos }: { anexos: AnexoPedido[] }) {
  const [aberta, setAberta] = useState<AnexoPedido | null>(null);
  return (
    <>
      <ul className="mt-1 flex flex-wrap gap-3">
        {anexos.map((a, i) => {
          const conteudo = (
            <>
              <span className="flex h-24 w-32 items-center justify-center overflow-hidden rounded-md bg-muted">
                {a.id && ehImagem(a) ? (
                  <img src={enderecoAnexo(a.id)} alt="" loading="lazy"
                    className="size-full object-cover transition-transform duration-300 group-hover:scale-105" />
                ) : ehImagem(a) ? <ImageIcon className="size-7 text-muted-foreground" /> : <FileText className="size-7 text-muted-foreground" />}
              </span>
              <span className="w-32 truncate text-xs font-medium" title={a.nome}>{a.nome}</span>
              <span className="text-[11px] text-muted-foreground">{a.id ? tamanho(a.tamanho) : "Arquivo não guardado"}</span>
            </>
          );
          const classe = "group flex flex-col gap-1 rounded-lg border border-border p-2 text-left text-foreground no-underline transition-all";
          return (
            <li key={`${a.id ?? a.nome}-${i}`}>
              {!a.id ? (
                <div className={cn(classe, "opacity-70")} title="Anexo enviado antes de os arquivos serem guardados: só o nome ficou.">{conteudo}</div>
              ) : ehImagem(a) ? (
                <button type="button" onClick={() => setAberta(a)} aria-label={`Abrir ${a.nome}`}
                  className={cn(classe, "hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md")}>{conteudo}</button>
              ) : (
                <a href={enderecoAnexo(a.id)} target="_blank" rel="noopener noreferrer" aria-label={`Abrir ${a.nome}`}
                  className={cn(classe, "hover:-translate-y-0.5 hover:border-primary/40 hover:shadow-md")}>{conteudo}</a>
              )}
            </li>
          );
        })}
      </ul>
      <Dialog open={aberta !== null} onOpenChange={(v) => !v && setAberta(null)}>
        {aberta?.id && (
          <DialogContent titulo={aberta.nome} className="max-w-4xl">
            <div className="flex flex-col gap-3">
              <img src={enderecoAnexo(aberta.id)} alt={aberta.nome}
                className="max-h-[70vh] w-full rounded-lg bg-muted object-contain" />
              <div className="flex justify-end gap-2">
                <Button variant="outline" asChild>
                  <a href={enderecoAnexo(aberta.id)} target="_blank" rel="noopener noreferrer"><ExternalLink /> Abrir em nova aba</a>
                </Button>
                <Button variant="outline" asChild>
                  <a href={enderecoAnexo(aberta.id)} download={aberta.nome}><Download /> Baixar</a>
                </Button>
              </div>
            </div>
          </DialogContent>
        )}
      </Dialog>
    </>
  );
}
