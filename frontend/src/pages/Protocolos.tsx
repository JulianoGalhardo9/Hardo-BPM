import { motion } from "motion/react";
import { ChevronRight, Copy, FileSearch, Search, X } from "lucide-react";
import { useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, type FiltroProtocolo, type ProtocoloResumo } from "@/api";
import { toast } from "@/components/ui/avisos";
import { Skeleton } from "@/components/ui/basicos";
import { Segmentado } from "@/components/ui/escolhas";
import { quando } from "./formatos";
import { CabecalhoPagina, SeloProtocolo, SeloSigla, SeloStatus, SeloTeste, Vazio } from "./visual";

const ABERTO = new Set(["em_andamento"]);

function passa(p: ProtocoloResumo, f: FiltroProtocolo) {
  if (f === "abertos") return ABERTO.has(p.status);
  if (f === "atencao") return p.alertas > 0;
  if (f === "encerrados") return !ABERTO.has(p.status);
  return true;
}

type Periodo = "todos" | "hoje" | "7" | "30" | "90";
type Ambiente = "todos" | "producao" | "teste";

const PERIODOS: { valor: Periodo; rotulo: string }[] = [
  { valor: "todos", rotulo: "Qualquer data" },
  { valor: "hoje", rotulo: "Abertos hoje" },
  { valor: "7", rotulo: "Últimos 7 dias" },
  { valor: "30", rotulo: "Últimos 30 dias" },
  { valor: "90", rotulo: "Últimos 90 dias" },
];

function noPeriodo(p: ProtocoloResumo, periodo: Periodo) {
  if (periodo === "todos") return true;
  const aberto = new Date(p.criada_em);
  const inicio = new Date();
  inicio.setHours(0, 0, 0, 0);
  if (periodo !== "hoje") inicio.setDate(inicio.getDate() - Number(periodo) + 1);
  return aberto >= inicio;
}

function Filtro({ rotulo, valor, aoMudar, children }: {
  rotulo: string; valor: string; aoMudar: (v: string) => void; children: ReactNode;
}) {
  return (
    <label className="flex flex-col gap-1 text-xs font-medium text-muted-foreground">
      {rotulo}
      <select value={valor} onChange={(e) => aoMudar(e.target.value)}
        className={"h-9 min-w-44 rounded-lg border border-border bg-card px-2.5 text-sm text-foreground shadow-xs transition-colors outline-none hover:border-zinc-300 focus:border-primary focus:ring-4 focus:ring-primary/15"
          + (valor !== "todos" ? " border-primary/50 bg-primary/[0.04]" : "")}>
        {children}
      </select>
    </label>
  );
}

/** Administração › Protocolos: o suporte procura qualquer pedido e abre o resumo completo dele. */
export default function Protocolos() {
  const [params, setParams] = useSearchParams();
  const [termo, setTermo] = useState(params.get("busca") ?? "");
  const busca = params.get("busca") ?? "";
  const filtro = (params.get("filtro") as FiltroProtocolo | null) ?? "todos";
  const processo = params.get("processo") ?? "todos";
  const periodo = (params.get("periodo") as Periodo | null) ?? "todos";
  const ambiente = (params.get("ambiente") as Ambiente | null) ?? "todos";
  const [lista, setLista] = useState<ProtocoloResumo[] | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const navegar = useNavigate();

  useEffect(() => {
    setLista(null);
    api.protocolos(busca, "todos").then(setLista).catch((e: Error) => setErro(e.message));
  }, [busca]);

  // a lista acompanha o que se digita (com uma pequena espera)
  useEffect(() => {
    const t = setTimeout(() => {
      if (termo.trim() !== busca) mudar({ busca: termo.trim() });
    }, 300);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [termo]);

  const mudar = (novo: { busca?: string; filtro?: FiltroProtocolo; processo?: string; periodo?: Periodo; ambiente?: Ambiente }) => {
    const valores: Record<string, string> = {
      busca: novo.busca ?? busca,
      filtro: novo.filtro ?? filtro,
      processo: novo.processo ?? processo,
      periodo: novo.periodo ?? periodo,
      ambiente: novo.ambiente ?? ambiente,
    };
    setParams(Object.fromEntries(Object.entries(valores).filter(([, v]) => v && v !== "todos")), { replace: true });
  };

  // clicar no número copia só o protocolo, para colar numa consulta no banco
  const copiar = async (protocolo: string) => {
    try {
      await navigator.clipboard.writeText(protocolo);
      toast.success(`Protocolo ${protocolo} copiado.`);
    } catch {
      toast.error("O navegador não deixou copiar.");
    }
  };

  // processos que aparecem na lista, para o filtro
  const processos = useMemo(() => {
    const m = new Map<string, string>();
    for (const p of lista ?? []) m.set(p.processo, p.nome_processo);
    return [...m].sort(([a], [b]) => a.localeCompare(b));
  }, [lista]);
  // os filtros de processo, data e ambiente valem antes do de situação (que mostra as contagens)
  const filtrados = useMemo(() => (lista ?? []).filter((p) =>
    (processo === "todos" || p.processo === processo)
    && noPeriodo(p, periodo)
    && (ambiente === "todos" || (ambiente === "teste") === Boolean(p.teste))), [lista, processo, periodo, ambiente]);
  const visiveis = useMemo(() => filtrados.filter((p) => passa(p, filtro)), [filtrados, filtro]);
  const contagem = (f: FiltroProtocolo) => filtrados.filter((p) => passa(p, f)).length;
  const comFiltro = processo !== "todos" || periodo !== "todos" || ambiente !== "todos" || filtro !== "todos";

  // Enter com um protocolo exato abre direto
  const procurar = (e: FormEvent) => {
    e.preventDefault();
    const t = termo.trim().replace(/^#/, "");
    const exato = (lista ?? []).find((p) => p.protocolo === t);
    if (exato) navegar(`/admin/protocolos/${exato.protocolo}`);
    else if (visiveis.length === 1) navegar(`/admin/protocolos/${visiveis[0].protocolo}`);
    else mudar({ busca: termo.trim() });
  };

  return (
    <div className="flex flex-col gap-6">
      <CabecalhoPagina titulo="Protocolos"
        subtitulo="Procure qualquer pedido para ver o que foi preenchido, em que etapa está e o que as automações fizeram." />

      <form onSubmit={procurar} role="search" className="relative">
        <label htmlFor="busca-protocolo" className="sr-only">Procurar protocolo</label>
        <Search aria-hidden="true" className="pointer-events-none absolute top-1/2 left-4 size-5 -translate-y-1/2 text-muted-foreground" />
        <input id="busca-protocolo" type="search" autoComplete="off" value={termo}
          onChange={(e) => setTermo(e.target.value)}
          placeholder="Protocolo, sigla ou nome do processo, ou quem pediu (ex.: 510001, FIN.01, Ana)"
          className="h-12 w-full rounded-xl border border-border bg-card pr-4 pl-12 text-[15px] shadow-xs transition-colors outline-none placeholder:text-muted-foreground hover:border-zinc-300 focus:border-primary focus:ring-4 focus:ring-primary/15" />
      </form>

      {lista && (
        <div className="flex flex-wrap items-end gap-3">
          <Filtro rotulo="Processo" valor={processo} aoMudar={(v) => mudar({ processo: v })}>
            <option value="todos">Todos os processos</option>
            {processos.map(([codigo, nome]) => <option key={codigo} value={codigo}>{codigo} · {nome}</option>)}
          </Filtro>
          <Filtro rotulo="Aberto em" valor={periodo} aoMudar={(v) => mudar({ periodo: v as Periodo })}>
            {PERIODOS.map((p) => <option key={p.valor} value={p.valor}>{p.rotulo}</option>)}
          </Filtro>
          <Filtro rotulo="Tipo" valor={ambiente} aoMudar={(v) => mudar({ ambiente: v as Ambiente })}>
            <option value="todos">Produção e teste</option>
            <option value="producao">Só produção</option>
            <option value="teste">Só teste (homologação)</option>
          </Filtro>
          {comFiltro && (
            <button type="button" onClick={() => mudar({ filtro: "todos", processo: "todos", periodo: "todos", ambiente: "todos" })}
              className="inline-flex h-9 items-center gap-1 rounded-lg px-2.5 text-sm text-muted-foreground transition-colors hover:bg-muted hover:text-foreground">
              <X className="size-4" /> Limpar filtros
            </button>
          )}
        </div>
      )}

      {lista && (
        <Segmentado<FiltroProtocolo> rotulo="Filtrar protocolos" valor={filtro} aoMudar={(f) => mudar({ filtro: f })}
          opcoes={[
            { valor: "todos", rotulo: "Todos", contagem: contagem("todos") },
            { valor: "abertos", rotulo: "Em andamento", contagem: contagem("abertos") },
            { valor: "atencao", rotulo: "Precisam de atenção", contagem: contagem("atencao") },
            { valor: "encerrados", rotulo: "Encerrados", contagem: contagem("encerrados") },
          ]} />
      )}

      {erro && <p className="rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">{erro}</p>}

      {lista === null && !erro && (
        <div className="flex flex-col gap-2">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-16 rounded-xl" />)}</div>
      )}

      {lista && visiveis.length === 0 && (
        <Vazio icone={FileSearch} titulo={busca ? `Nada encontrado para “${busca}”.` : comFiltro ? "Nenhum pedido com esses filtros." : "Nenhum pedido aqui."}>
          {busca ? "Confira o número do protocolo ou procure pelo nome de quem pediu." : comFiltro ? "Mude ou limpe os filtros." : "Os pedidos aparecem aqui assim que alguém envia um formulário."}
        </Vazio>
      )}

      {visiveis.length > 0 && (
        <div className="overflow-hidden rounded-xl border border-border bg-card shadow-xs">
          <div className="hidden grid-cols-[100px_minmax(0,1.3fr)_minmax(0,0.9fr)_minmax(0,1.6fr)_115px_115px_16px] gap-4 border-b border-border bg-muted/40 px-5 py-2.5 text-xs font-semibold text-muted-foreground lg:grid">
            <span>Protocolo</span><span>Processo</span><span>Solicitante</span><span>Onde está</span><span>Última mudança</span><span>Aberto em</span><span />
          </div>
          <ul>
            {visiveis.map((p, i) => (
              <motion.li key={p.protocolo} initial={{ opacity: 0 }} animate={{ opacity: 1, transition: { delay: Math.min(i * 0.02, 0.2) } }}
                className="border-b border-border/70 last:border-b-0">
                <Link to={`/admin/protocolos/${p.protocolo}`}
                  className="group grid grid-cols-1 gap-2 px-5 py-3.5 transition-colors hover:bg-primary/[0.03] lg:grid-cols-[100px_minmax(0,1.3fr)_minmax(0,0.9fr)_minmax(0,1.6fr)_115px_115px_16px] lg:items-center lg:gap-4">
                  <span className="flex items-center gap-2">
                    <button type="button" title="Copiar o protocolo" aria-label={`Copiar o protocolo ${p.protocolo}`}
                      onClick={(e) => { e.preventDefault(); e.stopPropagation(); void copiar(p.protocolo); }}
                      className="group/copiar inline-flex items-center gap-1 rounded-lg transition-transform active:scale-95">
                      <SeloProtocolo>{p.protocolo}</SeloProtocolo>
                      <Copy className="size-3.5 text-muted-foreground opacity-0 transition-opacity group-hover/copiar:opacity-100" />
                    </button>
                  </span>
                  <span className="flex min-w-0 items-center gap-2">
                    <SeloSigla>{p.processo}</SeloSigla>
                    <span className="truncate text-sm font-medium">{p.nome_processo}</span>
                    {p.teste && <SeloTeste />}
                  </span>
                  <span className="truncate text-sm">{p.solicitante}</span>
                  <span className="flex min-w-0">
                    <SeloStatus status={p.status}>{p.etapa_atual ?? p.situacao}</SeloStatus>
                  </span>
                  <span className="text-xs text-muted-foreground"><span className="lg:hidden">Última mudança: </span>{quando(p.atualizado_em)}</span>
                  <span className="text-xs text-muted-foreground"><span className="lg:hidden">Aberto em: </span>{quando(p.criada_em)}</span>
                  <ChevronRight className="hidden size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 lg:block" />
                </Link>
              </motion.li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
