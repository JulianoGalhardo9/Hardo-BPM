import {
  Ban,
  Timer,
  ArrowLeft,
  CircleAlert,
  CircleCheck,
  Clock,
  Copy,
  ExternalLink,
  Info,
  TriangleAlert,
  UserRound,
  type LucideIcon,
} from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, type AlertaSuporte, type Suporte } from "@/api";
import { toast } from "@/components/ui/avisos";
import { Card, Label, Skeleton, Textarea } from "@/components/ui/basicos";
import { Dialog, DialogContent } from "@/components/ui/sobreposicoes";
import { Button } from "@/components/ui/button";
import { Segmentado } from "@/components/ui/escolhas";
import { useAmbiente } from "@/components/FaixaAmbiente";
import { cn } from "@/lib/utils";
import { diaMes, quando } from "./formatos";
import FluxoPedido from "./FluxoPedido";
import { ESTADO, EVENTO } from "./PedidoDetalhe";
import { SeloProtocolo, SeloSigla, SeloStatus } from "./visual";

type Aba = "fluxo" | "formulario" | "etapas" | "automacoes" | "historico";

const ALERTA: Record<AlertaSuporte["nivel"], { icone: LucideIcon; cor: string }> = {
  erro: { icone: CircleAlert, cor: "border-red-200 bg-red-50 text-red-800" },
  atencao: { icone: TriangleAlert, cor: "border-amber-200 bg-amber-50 text-amber-900" },
  info: { icone: Info, cor: "border-border bg-muted/50 text-foreground" },
};

/** Texto simples com o resumo do pedido, para colar num chamado ou numa conversa. */
function resumoEmTexto(s: Suporte) {
  const p = s.pedido;
  const linhas = [
    `Protocolo #${p.protocolo} · ${p.processo} ${p.nome_processo} (versão ${s.rotulo_versao || s.versao})`,
    `Aberto por ${p.solicitante} (${s.solicitante_login}) em ${quando(p.criada_em)}`,
    `Situação: ${p.situacao}`,
  ];
  if (s.atual) linhas.push(`Com: ${s.atual.responsaveis.map((r) => r.nome).join(", ") || "ninguém"} desde ${quando(s.atual.desde)}`);
  for (const a of s.alertas) linhas.push(`! ${a.titulo}${a.detalhe ? `: ${a.detalhe}` : ""}`);
  linhas.push("", "Formulário:");
  for (const c of s.campos.filter((c) => c.visivel)) linhas.push(`- ${c.rotulo}: ${c.valor}${c.erro ? `  [${c.erro}]` : ""}`);
  if (s.execucoes.length) {
    linhas.push("", "Automações:");
    for (const x of s.execucoes) {
      linhas.push(`- ${quando(x.em)} ${x.procedure}: ${x.sucesso ? "ok" : `ERRO ${x.erro}`}`);
      linhas.push(`  ${Object.entries(x.parametros).map(([k, v]) => `${k}=${v}`).join(", ")}`);
    }
  }
  return linhas.join("\n");
}

function Dado({ rotulo, children }: { rotulo: string; children: React.ReactNode }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <dt className="text-xs text-muted-foreground">{rotulo}</dt>
      <dd className="text-sm font-medium break-words">{children}</dd>
    </div>
  );
}

/** Administração › Protocolos › #protocolo: tudo do pedido num lugar só, para o suporte. */
export default function ProtocoloSuporte() {
  const { protocolo = "" } = useParams();
  const [s, setS] = useState<Suporte | null>(null);
  const ambiente = useAmbiente();
  const [vencendo, setVencendo] = useState(false);
  // só em desenvolvimento: faz o prazo da etapa atual vencer agora (para demonstrar o escalonamento)
  const vencerPrazo = async () => {
    if (!s) return;
    setVencendo(true);
    try {
      setS(await api.vencerPrazo(s.pedido.protocolo));
      toast.success("Prazo vencido: o pedido seguiu para a próxima etapa.");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setVencendo(false);
    }
  };
  const [cancelando, setCancelando] = useState(false);
  const [motivo, setMotivo] = useState("");
  const [ocupado, setOcupado] = useState(false);
  const recarregar = () => api.suporte(protocolo).then(setS);
  const cancelar = async (ev: React.FormEvent) => {
    ev.preventDefault();
    if (!s || !motivo.trim()) return;
    setOcupado(true);
    try {
      await api.cancelarPedido(s.pedido.protocolo, motivo.trim());
      await recarregar();
      setCancelando(false);
      setMotivo("");
      toast.success("Pedido cancelado.");
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setOcupado(false);
    }
  };
  const [erro, setErro] = useState<string | null>(null);
  const [aba, setAba] = useState<Aba>("formulario");
  const [escondidos, setEscondidos] = useState(false);

  useEffect(() => {
    setS(null);
    api.suporte(protocolo).then((r) => {
      setS(r);
      if (r.pedido.status === "erro_automacao") setAba("automacoes");
    }).catch((e: Error) => setErro(e.message));
  }, [protocolo]);

  const passos = useMemo(() => {
    const grupos = new Map<string, Suporte["campos"]>();
    for (const c of s?.campos ?? []) {
      if (!c.visivel && !escondidos) continue;
      grupos.set(c.passo, [...(grupos.get(c.passo) ?? []), c]);
    }
    return [...grupos.entries()];
  }, [s, escondidos]);

  if (erro) {
    return (
      <div className="flex flex-col gap-4">
        <Link to="/admin/protocolos" className="voltar self-start"><ArrowLeft aria-hidden="true" /> Protocolos</Link>
        <p className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{erro}</p>
      </div>
    );
  }
  if (!s) return <div className="flex flex-col gap-4"><Skeleton className="h-40 rounded-xl" /><Skeleton className="h-24 rounded-xl" /><Skeleton className="h-72 rounded-xl" /></div>;

  const p = s.pedido;
  const errosForm = s.campos.filter((c) => c.erro).length;
  const falhas = s.execucoes.filter((x) => !x.sucesso).length;

  // clicar no número copia só o protocolo, para colar numa consulta no banco
  const copiarProtocolo = async () => {
    try {
      await navigator.clipboard.writeText(p.protocolo);
      toast.success(`Protocolo ${p.protocolo} copiado.`);
    } catch {
      toast.error("O navegador não deixou copiar.");
    }
  };

  const copiar = async () => {
    try {
      await navigator.clipboard.writeText(resumoEmTexto(s));
      toast.success("Resumo copiado. É só colar no chamado.");
    } catch {
      toast.error("O navegador não deixou copiar.");
    }
  };

  return (
    <div className="flex flex-col gap-6">
      {/* ---------- cabeçalho ---------- */}
      <Card className="gap-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link to="/admin/protocolos" className="voltar"><ArrowLeft aria-hidden="true" /> Protocolos</Link>
          <div className="flex flex-wrap gap-2">
            {ambiente?.ambiente === "dev" && s.atual && (
              <Button variant="outline" size="sm" disabled={vencendo} onClick={() => void vencerPrazo()}
                title="Só em desenvolvimento: faz o prazo da etapa atual vencer agora">
                <Timer /> Simular prazo vencido
              </Button>
            )}
            <Button variant="outline" size="sm" onClick={copiar}><Copy /> Copiar resumo</Button>
            {s.pedido.pode_cancelar && (
              <Button variant="outline" size="sm" onClick={() => setCancelando(true)}
                className="text-destructive hover:bg-destructive/10 hover:text-destructive">
                <Ban /> Cancelar pedido
              </Button>
            )}
            <Button variant="outline" size="sm" asChild>
              <Link to={`/pedidos/${p.protocolo}`}><ExternalLink /> Ver como o usuário vê</Link>
            </Button>
          </div>
        </div>
        <div className="flex min-w-0 flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
              <SeloSigla>{p.processo}</SeloSigla>
              versão {s.rotulo_versao || s.versao}
              {s.versao_atual !== null && s.versao_atual !== s.versao && <span>(a publicada hoje é a {s.versao_atual})</span>}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
              <h1 className="text-3xl font-semibold tracking-tight">{p.nome_processo}</h1>
              <span className="inline-flex items-center gap-2">
                <span className="text-xs text-muted-foreground">Protocolo</span>
                <button type="button" title="Copiar o protocolo" aria-label={`Copiar o protocolo ${p.protocolo}`}
                  onClick={() => void copiarProtocolo()}
                  className="group/copiar inline-flex items-center gap-1.5 rounded-lg transition-transform active:scale-95">
                  <SeloProtocolo grande>{p.protocolo}</SeloProtocolo>
                  <Copy className="size-4 text-muted-foreground opacity-0 transition-opacity group-hover/copiar:opacity-100" />
                </button>
              </span>
            </div>
            <SeloStatus status={p.status} className="self-start">{p.situacao}</SeloStatus>
        </div>
        <dl className="grid gap-x-6 gap-y-3 border-t border-border/70 pt-4 sm:grid-cols-2 lg:grid-cols-4">
          <Dado rotulo="Solicitante">{p.solicitante} <span className="font-normal text-muted-foreground">· {s.solicitante_login}</span></Dado>
          <Dado rotulo="Aberto em">{quando(p.criada_em)}</Dado>
          <Dado rotulo="Última mudança">{quando(s.atualizado_em)}</Dado>
          <Dado rotulo={p.concluida_em ? "Encerrado em" : "Encerrado"}>{p.concluida_em ? quando(p.concluida_em) : "Ainda não"}</Dado>
        </dl>
      </Card>

      {/* ---------- o que precisa de atenção ---------- */}
      {s.alertas.length > 0 && (
        <div className="flex flex-col gap-2" role="alert">
          {s.alertas.map((a, i) => {
            const al = ALERTA[a.nivel];
            const Icone = al.icone;
            return (
              <div key={i} className={cn("flex gap-3 rounded-xl border px-4 py-3", al.cor)}>
                <Icone className="mt-0.5 size-5 shrink-0" />
                <div className="flex min-w-0 flex-col gap-0.5">
                  <strong className="text-sm font-semibold">{a.titulo}</strong>
                  {a.detalhe && <span className="text-sm break-words opacity-90">{a.detalhe}</span>}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* ---------- onde está agora ---------- */}
      {s.atual && (
        <Card className="gap-4">
          <div className="flex items-center gap-3">
            <span className="flex size-9 items-center justify-center rounded-full bg-primary/10 text-primary"><Clock className="size-4" /></span>
            <div>
              <p className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">Onde está agora</p>
              <h2 className="text-lg font-semibold">{s.atual.titulo}</h2>
            </div>
          </div>
          <dl className="grid gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-4">
            <Dado rotulo={s.atual.responsavel_descricao ? `Com (${s.atual.responsavel_descricao})` : "Com"}>
              {s.atual.responsaveis.length === 0 ? (
                <span className="text-red-600">Ninguém</span>
              ) : (
                <span className="flex flex-col gap-1">
                  {s.atual.responsaveis.map((r) => (
                    <span key={r.login} className="inline-flex items-center gap-1.5">
                      <UserRound className="size-3.5 text-muted-foreground" />
                      {r.nome}
                      <span className="font-normal text-muted-foreground">· {r.login}</span>
                      {!r.ativo && <span className="rounded-full bg-red-50 px-1.5 text-[11px] text-red-700 ring-1 ring-red-200">sem acesso</span>}
                    </span>
                  ))}
                </span>
              )}
            </Dado>
            <Dado rotulo="Desde">{quando(s.atual.desde)}</Dado>
            <Dado rotulo="Parado há">{s.atual.dias_parado === 0 ? "Menos de 1 dia" : `${s.atual.dias_parado} dia${s.atual.dias_parado === 1 ? "" : "s"}`}</Dado>
            <Dado rotulo="Prazo">
              {s.atual.prazo
                ? <span className={cn(s.atual.atrasado && "text-red-600")}>{s.atual.atrasado ? "Atrasado · era até " : "Até "}{diaMes(s.atual.prazo)}</span>
                : "Sem limite"}
            </Dado>
          </dl>
        </Card>
      )}

      {/* ---------- detalhes ---------- */}
      <Segmentado<Aba> rotulo="Detalhes do pedido" valor={aba} aoMudar={setAba}
        opcoes={[
          { valor: "formulario", rotulo: "Formulário", perigo: errosForm > 0 },
          { valor: "etapas", rotulo: "Etapas" },
          { valor: "automacoes", rotulo: "Automações", perigo: falhas > 0 },
          { valor: "fluxo", rotulo: "Fluxo" },
          { valor: "historico", rotulo: "Histórico" },
        ]} />

      {aba === "fluxo" && (
        <Card className="gap-4">
          <h2 className="text-lg font-semibold">Fluxo do processo <span className="text-sm font-normal text-muted-foreground">· versão {s.rotulo_versao || s.versao}</span></h2>
          <FluxoPedido xml={s.bpmn} estados={s.estados} caminho={s.caminho} />
        </Card>
      )}

      {aba === "formulario" && (
        <Card className="gap-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-muted-foreground">
              O que a pessoa preencheu. “Gravado” é o valor guardado no pedido, que é o que vai para as procedures.
            </p>
            <label className="inline-flex cursor-pointer items-center gap-2 text-sm">
              <input type="checkbox" checked={escondidos} onChange={(e) => setEscondidos(e.target.checked)} className="size-4 accent-[var(--color-primary)]" />
              Mostrar campos escondidos pela condição
            </label>
          </div>
          {passos.map(([passo, campos]) => (
            <div key={passo} className="flex flex-col gap-2">
              <h3 className="text-xs font-semibold tracking-wider text-muted-foreground uppercase">{passo}</h3>
              <div className="overflow-x-auto rounded-lg border border-border">
                <table className="w-full text-sm">
                  <thead className="bg-muted/50 text-left text-xs text-muted-foreground">
                    <tr>
                      <th scope="col" className="w-[30%] px-3 py-2 font-semibold">Campo</th>
                      <th scope="col" className="w-[35%] px-3 py-2 font-semibold">Valor</th>
                      <th scope="col" className="px-3 py-2 font-semibold">Gravado</th>
                    </tr>
                  </thead>
                  <tbody>
                    {campos.map((c) => (
                      <tr key={c.id} className={cn("border-t border-border/70 align-top transition-colors hover:bg-muted/30",
                        c.erro && "bg-red-50/60 hover:bg-red-50", !c.visivel && "text-muted-foreground")}>
                        <td className="px-3 py-2.5">
                          <span className="font-medium">{c.rotulo}</span>
                          {c.obrigatorio && <span className="text-red-500"> *</span>}
                          <span className="block font-mono text-[11px] text-muted-foreground">{c.id} · {c.tipo}</span>
                          {!c.visivel && <span className="text-[11px] italic">escondido pela condição</span>}
                        </td>
                        <td className="px-3 py-2.5 break-words">
                          {c.valor}
                          {c.erro && <span className="mt-1 flex items-center gap-1 text-xs font-medium text-red-600"><CircleAlert className="size-3.5" /> {c.erro}</span>}
                        </td>
                        <td className="max-w-80 px-3 py-2.5 font-mono text-xs break-all text-muted-foreground">{c.bruto ?? "NULL"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </Card>
      )}

      {aba === "etapas" && <EtapasPercorridas etapas={p.etapas} caminho={s.caminho} />}

      {aba === "automacoes" && (
        <Card>
          <h2 className="text-lg font-semibold">Chamadas de procedure</h2>
          {s.execucoes.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhuma automação rodou neste pedido ainda.</p>
          ) : (
            <ul className="flex flex-col gap-4">
              {s.execucoes.map((x, i) => (
                <li key={i} className={cn("flex flex-col gap-3 rounded-lg border p-4", x.sucesso ? "border-border" : "border-red-200 bg-red-50/40")}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex min-w-0 flex-col">
                      <code className="font-mono text-sm font-semibold break-all">{x.procedure}</code>
                      <span className="text-xs text-muted-foreground">{x.etapa} · {quando(x.em)} · {x.duracao_ms} ms</span>
                    </div>
                    <span className={cn("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1",
                      x.sucesso ? "bg-emerald-50 text-emerald-700 ring-emerald-200" : "bg-red-50 text-red-700 ring-red-200")}>
                      {x.sucesso ? <CircleCheck className="size-3.5" /> : <CircleAlert className="size-3.5" />}
                      {x.sucesso ? "Sucesso" : "Erro"}
                    </span>
                  </div>
                  {x.erro && <p className="rounded-md border border-red-200 bg-white px-3 py-2 font-mono text-xs break-words text-red-700">{x.erro}</p>}
                  <div className="overflow-x-auto rounded-md border border-border bg-card">
                    <table className="w-full text-xs">
                      <thead className="bg-muted/50 text-left text-muted-foreground">
                        <tr><th scope="col" className="px-3 py-1.5 font-semibold">Parâmetro</th><th scope="col" className="px-3 py-1.5 font-semibold">Valor enviado</th></tr>
                      </thead>
                      <tbody>
                        {Object.entries(x.parametros).map(([k, v]) => (
                          <tr key={k} className="border-t border-border/70">
                            <td className="px-3 py-1.5 font-mono whitespace-nowrap">{k}</td>
                            <td className="px-3 py-1.5 font-mono break-all">{v}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {x.resultado && (
                    <p className="text-xs text-muted-foreground">Devolveu: <code className="font-mono break-all text-foreground">{x.resultado}</code></p>
                  )}
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}

      {aba === "historico" && (
        <Card>
          <h2 className="text-lg font-semibold">Histórico</h2>
          <ul className="flex flex-col">
            {p.eventos.map((ev, i) => {
              const tipo = EVENTO[ev.tipo] ?? EVENTO.tarefa;
              const Icone = tipo.icone;
              return (
                <li key={i} className="flex gap-3 border-t border-border/70 py-3 first:border-t-0">
                  <span className={cn("flex size-8 shrink-0 items-center justify-center rounded-full", tipo.cor)}><Icone className="size-4" /></span>
                  <div className="flex min-w-0 flex-col gap-0.5">
                    <span className="text-sm font-medium">{ev.tipo === "comentario" ? `${ev.usuario} comentou` : ev.titulo}</span>
                    <span className="text-xs text-muted-foreground">{quando(ev.em)}{ev.usuario && ev.tipo !== "comentario" ? ` · por ${ev.usuario}` : ""}</span>
                    {ev.detalhe && <p className="mt-1 rounded-lg bg-muted/60 px-3 py-2 text-sm break-words whitespace-pre-wrap">{ev.detalhe}</p>}
                  </div>
                </li>
              );
            })}
          </ul>
        </Card>
      )}

      <Dialog open={cancelando} onOpenChange={setCancelando}>
        <DialogContent titulo={`Cancelar o pedido #${p.protocolo}?`} className="max-w-lg">
          <form onSubmit={cancelar} className="flex flex-col gap-4">
            <p className="-mt-1 text-sm text-muted-foreground">
              O pedido para aqui: as tarefas abertas saem da lista de quem estava com elas, e quem pediu e quem estava com a tarefa recebem um aviso. Não dá para desfazer.
            </p>
            <div className="flex flex-col gap-2">
              <Label htmlFor="motivo-cancelar">Motivo do cancelamento</Label>
              <Textarea id="motivo-cancelar" required autoFocus rows={3} maxLength={2000} placeholder="Ex.: aberto em duplicidade"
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

// ---------------- aba Etapas: só as etapas por onde o pedido passou, na ordem em que passou ----------------

const PASSOU = new Set(["feito", "atual", "erro"]);

function EtapasPercorridas({ etapas, caminho }: { etapas: Suporte["pedido"]["etapas"]; caminho: Suporte["caminho"] }) {
  const lista = useMemo(() => {
    const porId = new Map(etapas.map((e) => [e.id, e]));
    if (!caminho?.length) {
      // pedido antigo, sem o caminho guardado: as etapas alcançadas, na ordem do fluxo
      return etapas.filter((e) => PASSOU.has(e.estado)).map((e) => ({ etapa: e, vezes: 1 }));
    }
    const ordem = [caminho[0][0], ...caminho.map(([, para]) => para)];
    const vezes = new Map<string, number>();
    for (const id of ordem) vezes.set(id, (vezes.get(id) ?? 0) + 1);
    const vistos = new Set<string>();
    const saida: { etapa: (typeof etapas)[number]; vezes: number }[] = [];
    for (const id of ordem) {
      const e = porId.get(id);
      if (!e || vistos.has(id) || !PASSOU.has(e.estado)) continue;
      vistos.add(id);
      saida.push({ etapa: e, vezes: vezes.get(id) ?? 1 });
    }
    return saida;
  }, [etapas, caminho]);

  return (
    <Card>
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-lg font-semibold">Etapas</h2>
        <span className="text-sm text-muted-foreground">
          {lista.length} etapa{lista.length === 1 ? "" : "s"} percorrida{lista.length === 1 ? "" : "s"}
        </span>
      </div>
      {lista.length === 0 ? (
        <p className="text-sm text-muted-foreground">O pedido ainda não passou por nenhuma etapa.</p>
      ) : (
        <ol className="flex flex-col">
          {lista.map(({ etapa: e, vezes }, i) => {
            const est = ESTADO[e.estado];
            const Icone = est.icone;
            const atraso = i * 0.08;
            return (
              <motion.li key={e.id} className="relative flex gap-4 pb-5 last:pb-0"
                initial={{ opacity: 0, x: -12 }} animate={{ opacity: 1, x: 0 }}
                transition={{ delay: atraso, duration: 0.3, ease: "easeOut" }}>
                {i < lista.length - 1 && (
                  <motion.span aria-hidden="true" className="absolute top-8 bottom-0 left-[15px] w-0.5 origin-top bg-border"
                    initial={{ scaleY: 0 }} animate={{ scaleY: 1 }} transition={{ delay: atraso + 0.15, duration: 0.35 }} />
                )}
                <motion.span className={cn("relative z-10 flex size-8 shrink-0 items-center justify-center rounded-full", est.bola)}
                  initial={{ scale: 0.4 }} animate={{ scale: 1 }}
                  transition={{ delay: atraso, type: "spring", stiffness: 420, damping: 18 }}>
                  {e.estado === "atual" && (
                    <motion.span aria-hidden="true" className="absolute inset-0 rounded-full bg-primary/30"
                      animate={{ scale: [1, 1.7], opacity: [0.6, 0] }}
                      transition={{ duration: 1.6, repeat: Infinity, ease: "easeOut" }} />
                  )}
                  <Icone className="relative size-4" strokeWidth={2.5} />
                </motion.span>
                <span className="flex min-w-0 flex-col pt-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <strong className="text-[15px] font-medium">{e.titulo}</strong>
                    {vezes > 1 && (
                      <span className="rounded-full bg-secondary px-2 py-0.5 text-xs text-muted-foreground">passou {vezes} vezes</span>
                    )}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {[est.rotulo, e.concluida_por ? `por ${e.concluida_por} em ${quando(e.concluida_em)}` : e.responsavel].filter(Boolean).join(" · ")}
                  </span>
                </span>
              </motion.li>
            );
          })}
        </ol>
      )}
    </Card>
  );
}
