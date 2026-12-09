import { useEffect, useMemo, useRef, useState } from "react";
import { motion } from "motion/react";
import { ArrowLeft, ArrowRight, Check, CircleAlert, CircleCheck, Eye, ListChecks, LoaderCircle, Trash2, TriangleAlert } from "lucide-react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, ErroComLocal, type ProblemaVerificacao, type ProcedureCatalogo, type Funcao, type Processo, type PublicacaoProcesso, type UsuarioAdmin } from "../api";
import EditorFormulario from "../construtor/EditorFormulario";
import ExportarDados from "../construtor/ExportarDados";
import { PublicarAmbientes } from "../construtor/PublicarAmbientes";
import ModeladorBpmn from "../construtor/ModeladorBpmn";
import Versoes from "../construtor/Versoes";
import { Confirmacao } from "@/components/Confirmacao";
import { toast } from "@/components/ui/avisos";
import { Card, Input, Label } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { SeloSigla } from "./visual";
import { useAmbiente } from "@/components/FaixaAmbiente";
import { CampoArea } from "../construtor/CampoArea";

type Aba = "comecar" | "etapas" | "formulario" | "exportar" | "publicar" | "versoes";
const ABAS: { id: Aba; titulo: string }[] = [
  { id: "comecar", titulo: "1. Começar" },
  { id: "etapas", titulo: "2. Fluxo" },
  { id: "formulario", titulo: "3. Formulário" },
  { id: "exportar", titulo: "4. Exportar dados" },
  { id: "publicar", titulo: "5. Publicar" },
  { id: "versoes", titulo: "Versões" },
];
/** Onde o backend diz que está o problema -> aba da tela. */
const ABA_DE: Record<string, Aba> = { comecar: "comecar", etapas: "etapas", formulario: "formulario", exportacao: "exportar" };
const NOME_ABA: Record<string, string> = { comecar: "Começar", etapas: "Fluxo", formulario: "Formulário", exportacao: "Exportar dados" };
/** Pedido para a aba mostrar e destacar um item (campo, etapa ou função). `n` muda a cada pedido. */
export type Foco = { item: string | null; n: number };

export default function ConstrutorEditor() {
  const { codigo = "" } = useParams();
  const [processo, setProcesso] = useState<Processo | null>(null);
  const [problemas, setProblemas] = useState<ProblemaVerificacao[]>([]);
  const [versaoPublicada, setVersaoPublicada] = useState<number | null>(null);
  // números que a pessoa vê (5, 5.1…): o rascunho sobe 1 se o fluxo mudou, 0.1 se não
  const [rotulos, setRotulos] = useState<{ publicada: string | null; rascunho: string }>({ publicada: null, rascunho: "1" });
  const lerRotulos = (x: { rotulo_publicada: string | null; rotulo_rascunho: string }) =>
    setRotulos({ publicada: x.rotulo_publicada, rascunho: x.rotulo_rascunho });
  const [temRascunho, setTemRascunho] = useState(false);
  // homologação e envio para produção (aba Publicar e selos do topo)
  const [pub, setPub] = useState<PublicacaoProcesso | null>(null);
  const lerPublicacao = () => api.publicacao(codigo).then(setPub).catch(() => undefined);
  const [catalogo, setCatalogo] = useState<ProcedureCatalogo[]>([]);
  const [usuarios, setUsuarios] = useState<UsuarioAdmin[]>([]);
  const [funcoes, setFuncoes] = useState<Funcao[]>([]);
  const [areas, setAreas] = useState<string[]>([]); // áreas dos outros processos, para sugerir
  const [recarga, setRecarga] = useState(0); // muda quando o rascunho é trocado por inteiro
  const [apagando, setApagando] = useState(false);
  const navegar = useNavigate();
  // produção: nada se edita aqui (vem da homologação, com a aprovação de 2 admins)
  const producao = useAmbiente()?.ambiente === "prod";
  const [busca] = useSearchParams();
  const [aba, setAba] = useState<Aba>(() => (ABAS.some((a) => a.id === busca.get("aba")) ? busca.get("aba") as Aba : "comecar"));
  const [salvo, setSalvo] = useState<"salvo" | "salvando" | "erro">("salvo");
  const [aviso, setAviso] = useState<{ tipo: "ok" | "erro"; texto: string; onde?: string | null; item?: string | null } | null>(null);
  const [foco, setFoco] = useState<Foco>({ item: null, n: 0 });
  /** Resultado do botão "Conferir fluxo" (null = ainda não conferido desde a última mudança). */
  const [conferencia, setConferencia] = useState<ProblemaVerificacao[] | "conferindo" | null>(null);
  /** Leva a pessoa até onde está o problema: abre a aba e destaca o item. */
  const irPara = (onde: string | null | undefined, item: string | null | undefined) => {
    const destino = onde ? ABA_DE[onde] : undefined;
    if (!destino) return;
    setAba(destino);
    setFoco((f) => ({ item: item ?? null, n: f.n + 1 }));
  };
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    Promise.all([api.rascunho(codigo), api.catalogo()])
      .then(([r, cat]) => {
        setProcesso(r.processo);
        setProblemas(r.problemas);
        setVersaoPublicada(r.versao_publicada);
        setTemRascunho(Boolean(r.tem_rascunho));
        lerRotulos(r);
        setCatalogo(cat);
      })
      .catch((e: Error) => setAviso({ tipo: "erro", texto: e.message }));
    void lerPublicacao();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [codigo]);
  useEffect(() => {
    api.usuarios().then(setUsuarios).catch(() => undefined);
    api.funcoes().then(setFuncoes).catch(() => undefined);
    api.construtorProcessos().then((ps) => setAreas(ps.map((p) => p.area))).catch(() => undefined);
  }, []);
  const recarregarFuncoes = () => {
    api.funcoes().then(setFuncoes).catch(() => undefined);
  };

  // salvamento automático do rascunho (espera a pessoa parar de mexer)
  const mudar = (p: Processo) => {
    setProcesso(p);
    setConferencia(null);
    setSalvo("salvando");
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(async () => {
      try {
        const r = await api.salvarRascunho(p);
        setProblemas(r.problemas);
        setTemRascunho(Boolean(r.tem_rascunho));
        lerRotulos(r);
        setSalvo("salvo");
        setAviso((a) => (a?.tipo === "erro" ? null : a)); // salvou: o erro anterior foi corrigido
      } catch (e) {
        setSalvo("erro");
        const local = e instanceof ErroComLocal ? e : null;
        setAviso({ tipo: "erro", texto: (e as Error).message, onde: local?.onde, item: local?.item });
        if (local) irPara(local.onde, local.item); // leva direto para onde está o erro
      }
    }, 700);
  };
  useEffect(() => () => window.clearTimeout(timer.current), []);

  const idsComProblema = useMemo(() => new Set(problemas.map((p) => p.item).filter(Boolean) as string[]), [problemas]);

  if (!processo)
    return aviso ? (
      <p role="alert" className="flex items-start gap-2 rounded-lg border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">
        <CircleAlert className="mt-0.5 size-4 shrink-0" /> {aviso.texto}
      </p>
    ) : null;

  /** Rascunho → homologação; depois relê tudo (o rascunho passa a partir da versão em teste). */
  const publicarEmHomologacao = async () => {
    setAviso(null);
    window.clearTimeout(timer.current);
    await api.salvarRascunho(processo);
    await api.publicarEmHomologacao(processo.codigo);
    const novo = await api.rascunho(processo.codigo);
    setProcesso(novo.processo);
    setProblemas(novo.problemas);
    setTemRascunho(Boolean(novo.tem_rascunho));
    lerRotulos(novo);
    setSalvo("salvo");
    await lerPublicacao();
  };

  /** Salva na hora e confere só o desenho: funções, setas, decisões e procedures das automações. */
  const conferirFluxo = async () => {
    setConferencia("conferindo");
    window.clearTimeout(timer.current);
    try {
      const r = await api.salvarRascunho(processo);
      setProblemas(r.problemas);
      lerRotulos(r);
      setSalvo("salvo");
      setConferencia(r.problemas.filter((p) => p.onde === "etapas"));
    } catch (e) {
      setConferencia(null);
      setSalvo("erro");
      const local = e instanceof ErroComLocal ? e : null;
      setAviso({ tipo: "erro", texto: (e as Error).message, onde: local?.onde, item: local?.item });
      if (local) irPara(local.onde, local.item);
    }
  };

  const descartar = async () => {
    if (!window.confirm("Descartar todas as alterações não publicadas?")) return;
    try {
      await api.descartarRascunho(processo.codigo);
      const r = await api.rascunho(processo.codigo);
      setProcesso(r.processo);
      setProblemas(r.problemas);
      setTemRascunho(Boolean(r.tem_rascunho));
      lerRotulos(r);
      setRecarga((n) => n + 1);
      setAviso({ tipo: "ok", texto: `Alterações descartadas. O rascunho voltou a ser igual à versão ${pub?.homologacao ? "em homologação" : "no ar"}.` });
    } catch (e) {
      setAviso({ tipo: "erro", texto: (e as Error).message });
    }
  };

  const recarregarRascunho = async () => {
    const r = await api.rascunho(processo.codigo);
    setProcesso(r.processo);
    setProblemas(r.problemas);
    setTemRascunho(Boolean(r.tem_rascunho));
    lerRotulos(r);
    setRecarga((n) => n + 1);
    setAba("etapas");
  };

  const apagar = async () => {
    try {
      await api.apagarProcesso(processo.codigo);
      toast.success(`Processo ${processo.codigo} apagado.`);
      navegar("/admin/construtor");
    } catch (e) {
      toast.error((e as Error).message);
      setApagando(false);
    }
  };

  // formulário ainda vazio (processo recém-criado): não acusa nada na aba; o Publicar continua avisando
  const formularioVazio = processo.formulario.passos.every((p) => p.secoes.every((s) => s.campos.length === 0));
  const porAba = (onde: string) =>
    onde === "formulario" && formularioVazio ? 0 : problemas.filter((p) => p.onde === onde).length;

  return (
    <div className="construtor">
      <Card className="gap-5 pb-0">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <Link to="/admin/construtor" className="voltar"><ArrowLeft aria-hidden="true" /> Construtor</Link>
          <div className="flex flex-wrap items-center gap-3">
            {!producao && <span role="status"
              className={cn("inline-flex items-center gap-1.5 text-xs font-medium transition-colors",
                salvo === "erro" ? "text-destructive" : salvo === "salvando" ? "text-muted-foreground" : "text-emerald-700")}>
              {salvo === "salvando" ? <LoaderCircle className="size-3.5 animate-spin" />
                : salvo === "erro" ? <CircleAlert className="size-3.5" /> : <Check className="size-3.5" />}
              {salvo === "salvando" ? "Salvando…" : salvo === "erro" ? "Erro ao salvar" : "Rascunho salvo"}
            </span>}
            <Button type="button" variant="outline" size="sm" onClick={() => setApagando(true)}
              className="border-destructive/30 text-destructive hover:border-destructive/60 hover:bg-destructive/10 hover:text-destructive">
              <Trash2 /> Apagar processo
            </Button>
          </div>
        </div>
        <div className="flex min-w-0 flex-col gap-2">
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <SeloSigla>{processo.codigo}</SeloSigla>
            <span>{processo.area}</span>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
            <h1 className="text-3xl font-semibold tracking-tight">{processo.nome}</h1>
            <span className="flex flex-wrap items-center gap-2 text-xs">
              {temRascunho && <span className="rounded-full bg-muted px-2.5 py-1 font-medium text-muted-foreground">Rascunho da v{rotulos.rascunho}</span>}
              {pub?.rotulo_homologacao && (
                <span className="rounded-full bg-amber-50 px-2.5 py-1 font-medium text-amber-800 ring-1 ring-amber-200">
                  {pub.envio ? `Aguardando aprovação: v${pub.rotulo_homologacao}` : `Publicado na homologação: v${pub.rotulo_homologacao}`}
                </span>
              )}
              {versaoPublicada
                ? <span className="rounded-full bg-emerald-50 px-2.5 py-1 font-medium text-emerald-700 ring-1 ring-emerald-200">No ar: v{rotulos.publicada ?? versaoPublicada}</span>
                : !pub?.rotulo_homologacao && <span className="rounded-full bg-zinc-100 px-2.5 py-1 font-medium text-zinc-600 ring-1 ring-zinc-200">Ainda não publicado</span>}
            </span>
          </div>
        </div>
        <div className="-mx-6 flex gap-1 overflow-x-auto border-t border-border/70 px-4" role="tablist">
          {ABAS.map((a) => {
            const n = a.id === "etapas" ? porAba("etapas") : a.id === "formulario" ? porAba("formulario") : a.id === "exportar" ? porAba("exportacao") : 0;
            const ativa = aba === a.id;
            return (
              <button key={a.id} type="button" role="tab" aria-selected={ativa} onClick={() => setAba(a.id)}
                className={cn("relative inline-flex h-12 shrink-0 items-center gap-2 rounded-t-lg px-3.5 text-sm font-medium whitespace-nowrap transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/40",
                  ativa ? "text-foreground" : "text-muted-foreground hover:bg-muted/60 hover:text-foreground",
                  a.id === "versoes" && "ml-auto")}>
                {a.titulo}
                {n > 0 && (
                  <span aria-label={`${n} pendência(s)`}
                    className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-amber-100 px-1.5 text-[11px] font-semibold text-amber-800 tabular-nums">{n}</span>
                )}
                {ativa && (
                  <motion.span layoutId="aba-construtor" className="absolute inset-x-2 bottom-0 h-0.5 rounded-full bg-primary"
                    transition={{ type: "spring", stiffness: 500, damping: 40 }} />
                )}
              </button>
            );
          })}
        </div>
      </Card>

      {producao && (
        <p className="flex items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50 px-4 py-3 text-sm text-indigo-900">
          <Eye className="size-4 shrink-0" /> Produção: só leitura. As alterações chegam da homologação, com a aprovação de 2 admins (aba Publicar).
        </p>
      )}

      {aviso && (aviso.tipo === "erro" ? (
        <div role="alert" className="flex flex-wrap items-center gap-3 rounded-xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">
          <TriangleAlert className="size-5 shrink-0" />
          <span className="min-w-0 flex-1">
            <strong className="block font-semibold">Não foi possível salvar</strong>
            {aviso.texto}
          </span>
          {aviso.onde && ABA_DE[aviso.onde] && (
            <button type="button" onClick={() => irPara(aviso.onde, aviso.item)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-destructive/40 bg-white px-3 py-1.5 font-medium transition-colors hover:bg-destructive/10">
              Ir para {NOME_ABA[aviso.onde]} <ArrowRight className="size-4" />
            </button>
          )}
          <button type="button" onClick={() => setAviso(null)} className="text-xs underline-offset-2 hover:underline">Fechar</button>
        </div>
      ) : (
        <motion.p role="status" initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }}
          className="flex items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          <CircleCheck className="size-5 shrink-0" />
          <span className="min-w-0 flex-1">{aviso.texto}</span>
          <button type="button" onClick={() => setAviso(null)} className="text-xs underline-offset-2 hover:underline">Fechar</button>
        </motion.p>
      ))}

      <div inert={producao} className="contents">
      {aba === "comecar" && (
        <Card className="gap-5">
          <h2 className="text-base font-semibold">Começar</h2>
          <div className="grid gap-4 sm:grid-cols-[160px_minmax(0,1fr)_200px]">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="processo-codigo">Código</Label>
              <Input id="processo-codigo" className="font-mono" value={processo.codigo} readOnly />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="processo-nome">Nome</Label>
              <Input id="processo-nome" autoFocus={aviso?.onde === "comecar"} value={processo.nome} onChange={(e) => mudar({ ...processo, nome: e.target.value })} />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="processo-area">Área</Label>
              <CampoArea id="processo-area" valor={processo.area} areas={areas} aoMudar={(area) => mudar({ ...processo, area })} />
            </div>
            <div className="flex flex-col gap-1.5 sm:col-span-3">
              <Label htmlFor="processo-descricao">Descrição <span className="font-normal text-muted-foreground">(aparece no cartão do processo)</span></Label>
              <Input id="processo-descricao" value={processo.descricao} onChange={(e) => mudar({ ...processo, descricao: e.target.value })} />
            </div>
            <div className="flex flex-col gap-1.5 sm:col-span-3">
              <Label htmlFor="processo-cancelar">
                Quem mais pode cancelar <span className="font-normal text-muted-foreground">(além de quem pediu e dos admins)</span>
              </Label>
              <select id="processo-cancelar" value={processo.funcaoCancelar ?? ""}
                className="h-9 rounded-lg border border-border bg-card px-3 text-sm sm:max-w-sm"
                onChange={(e) => mudar({ ...processo, funcaoCancelar: e.target.value || null })}>
                <option value="">Ninguém</option>
                {funcoes.map((f) => <option key={f.id} value={f.id}>{f.nome}</option>)}
              </select>
              <p className="text-xs text-muted-foreground">A função escolhida vê e cancela qualquer pedido deste processo (o “cancelamento forçado”).</p>
            </div>
          </div>
        </Card>
      )}

      {aba === "etapas" && !producao && (
        <Card className="gap-3 p-4" aria-label="Conferir o fluxo">
          <div className="flex flex-wrap items-center justify-end gap-3">
            <Button type="button" onClick={() => void conferirFluxo()} disabled={conferencia === "conferindo"}>
              {conferencia === "conferindo" ? <LoaderCircle className="animate-spin" /> : <ListChecks />}
              Conferir fluxo
            </Button>
          </div>
          {Array.isArray(conferencia) && (conferencia.length === 0 ? (
            <p role="status" className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2.5 text-sm text-emerald-800">
              <CircleCheck className="size-4 shrink-0" /> Tudo certo com o fluxo: toda atividade tem responsável, as decisões têm saída e nenhuma etapa ficou sem caminho.
            </p>
          ) : (
            <div role="alert" className="flex flex-col gap-2">
              <p className="m-0 text-sm font-medium text-amber-800">
                {conferencia.length === 1 ? "Há 1 ponto para corrigir no fluxo" : `Há ${conferencia.length} pontos para corrigir no fluxo`}. Clique para ir até ele.
              </p>
              <ul className="flex flex-col gap-2">
                {conferencia.map((p, i) => (
                  <li key={i}>
                    <button type="button" onClick={() => irPara(p.onde, p.item)}
                      className="flex w-full items-center gap-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-left text-sm transition-all hover:border-amber-400 hover:shadow-sm">
                      <TriangleAlert className="size-4 shrink-0 text-amber-600" />
                      <span className="min-w-0 flex-1 text-zinc-800">{p.mensagem}</span>
                      <ArrowRight className="size-4 shrink-0 text-amber-700" />
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </Card>
      )}

      {aba === "etapas" && (
        <ModeladorBpmn key={recarga} processo={processo} catalogo={catalogo} usuarios={usuarios} funcoes={funcoes} aoMudarFuncoes={recarregarFuncoes} idsComProblema={idsComProblema} foco={foco} aoMudar={mudar} />
      )}
      </div>

      {aba === "versoes" && (
        <Versoes codigo={processo.codigo} temAlteracoes podeRestaurar={!producao} aoRestaurar={() => void recarregarRascunho()}
          aoApagar={() => void api.rascunho(processo.codigo).then((r) => {
            setProcesso(r.processo);
            setProblemas(r.problemas);
            setVersaoPublicada(r.versao_publicada);
            lerRotulos(r);
            void lerPublicacao();
          })} />
      )}

      <Confirmacao
        aberto={apagando}
        titulo={`Apagar o processo ${processo.codigo}?`}
        texto="Ele some do Workspace e do Construtor, e ninguém consegue abrir pedidos novos. Os pedidos já feitos continuam no histórico de quem participou. Só dá para apagar quando não há pedidos em andamento."
        botao="Apagar processo"
        aoConfirmar={() => void apagar()}
        aoFechar={() => setApagando(false)}
      />

      <div inert={producao} className="contents">
      {aba === "formulario" && (
        <EditorFormulario processo={processo} catalogo={catalogo} idsComProblema={idsComProblema} foco={foco} aoMudar={mudar} />
      )}

      {aba === "exportar" && (
        <ExportarDados processo={processo} problemas={problemas} foco={foco} aoMudar={mudar} />
      )}
      </div>

      {aba === "publicar" && (
        <Card className="gap-5">
          <div className="flex items-center gap-3">
            <span className={cn("flex size-10 shrink-0 items-center justify-center rounded-full",
              problemas.length === 0 ? "bg-emerald-50 text-emerald-600" : "bg-amber-50 text-amber-600")}>
              {problemas.length === 0 ? <CircleCheck className="size-5" /> : <TriangleAlert className="size-5" />}
            </span>
            <div className="flex flex-col">
              <h2 className="text-base font-semibold">Verificação</h2>
              <p className="text-sm text-muted-foreground">
                {problemas.length === 0
                  ? "Tudo certo: toda atividade tem uma função responsável, as procedures estão ligadas e não há etapas sem saída."
                  : `Corrija ${problemas.length === 1 ? "este ponto" : `estes ${problemas.length} pontos`} para poder publicar. Clique ${problemas.length === 1 ? "nele" : "num deles"} para ir até lá.`}
              </p>
            </div>
          </div>
          {problemas.length > 0 && (
            <ul className="flex flex-col gap-2">
              {problemas.map((p, i) => (
                <li key={i}>
                  <button type="button" onClick={() => irPara(p.onde, p.item)}
                    className="group flex w-full items-center gap-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2.5 text-left text-sm transition-all hover:border-amber-400 hover:shadow-sm">
                    <TriangleAlert className="size-4 shrink-0 text-amber-600" />
                    <span className="shrink-0 rounded-md bg-white px-2 py-0.5 text-xs font-semibold text-amber-800 ring-1 ring-amber-200">
                      {NOME_ABA[p.onde] ?? "Geral"}
                    </span>
                    <span className="min-w-0 flex-1 text-zinc-800">{p.mensagem}</span>
                    <ArrowRight className="size-4 shrink-0 text-amber-700 opacity-0 transition-opacity group-hover:opacity-100" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
      {aba === "publicar" && (
        <PublicarAmbientes codigo={processo.codigo} pub={pub} aoMudar={setPub}
          temRascunho={temRascunho || (!pub?.homologacao && !versaoPublicada)}
          rotuloRascunho={rotulos.rascunho} rotuloNoAr={rotulos.publicada}
          bloqueado={problemas.length > 0 || salvo === "salvando"} producao={producao}
          aoPublicarHomologacao={async () => {
            try {
              await publicarEmHomologacao();
            } catch (e) {
              await lerPublicacao();
              throw e;
            }
          }}
          aoDescartar={versaoPublicada || pub?.homologacao ? () => void descartar() : undefined} />
      )}
    </div>
  );
}
