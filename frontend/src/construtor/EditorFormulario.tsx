import { ArrowLeft, ArrowRight, Check, Eye, GripVertical, PencilRuler, Plus, Trash2, X } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useRef, useState } from "react";
import type { Foco } from "../pages/ConstrutorEditor";
import { Segmentado } from "@/components/ui/escolhas";
import { api, type Campo, type Condicao, type Exibicao, type FonteLista, type ProcedureCatalogo, type Processo, type TipoCampo, type TipoObjeto } from "../api";
import CampoFormulario from "../formulario/CampoFormulario";
import { aplicarValores, visivel, type Respostas } from "../formulario/condicoes";
import { FORMATOS, soNumeros } from "../formulario/mascara";
import { idUnico, ligarParametros, slug, todosCampos } from "./util";

const TIPOS: { tipo: TipoCampo; rotulo: string }[] = [
  { tipo: "texto", rotulo: "Texto curto" },
  { tipo: "texto_longo", rotulo: "Texto longo" },
  { tipo: "numero", rotulo: "Número" },
  { tipo: "data", rotulo: "Data" },
  { tipo: "escolha_unica", rotulo: "Escolha única" },
  { tipo: "escolha_multipla", rotulo: "Escolha múltipla" },
  { tipo: "lista", rotulo: "Objeto de banco de dados" },
  { tipo: "anexo", rotulo: "Anexo" },
  { tipo: "tabela", rotulo: "Tabela de itens" },
  { tipo: "informativo", rotulo: "Texto informativo" },
];
const MOLA = { type: "spring", stiffness: 500, damping: 38 } as const;
/** Colunas da grade (6) → largura gravada no componente (1 = 1/3, 4 = 1/2, 2 = 2/3, 3 = inteira). */
const LARGURA_DO_SPAN: Record<number, number> = { 2: 1, 3: 4, 4: 2, 6: 3 };
const NOME_LARGURA: Record<number, string> = { 1: "1/3", 4: "1/2", 2: "2/3", 3: "Inteira" };
// o botão (tipo "consulta") é o objeto de banco de dados que aparece como botão
const ROTULO_TIPO: Record<string, string> = { ...Object.fromEntries(TIPOS.map((t) => [t.tipo, t.rotulo])), consulta: "Objeto de banco de dados" };

type Caminho = { passo: number; secao: number; campo: number };
/** O que está sendo arrastado na estrutura: um passo inteiro ou uma seção (só troca dentro do passo). */
type Arrasto = { tipo: "passo"; passo: number } | { tipo: "secao"; passo: number; secao: number } | ({ tipo: "campo" } & Caminho);

/** Tira o item de `de` e coloca na posição `para`. */
function moverItem<T>(lista: T[], de: number, para: number) {
  const [item] = lista.splice(de, 1);
  lista.splice(para, 0, item);
}

function novoCampo(tipo: TipoCampo, existentes: Set<string>): Campo {
  const rotulo = tipo === "consulta" ? "Consultar" : tipo === "lista" ? "Novo objeto" : `Novo ${ROTULO_TIPO[tipo].toLowerCase()}`;
  return {
    id: idUnico(slug(rotulo), existentes), tipo, rotulo, ajuda: null, obrigatorio: false,
    somenteLeitura: false, padrao: null, largura: tipo === "tabela" || tipo === "informativo" ? 3 : 1,
    opcoes: tipo.startsWith("escolha") ? [{ valor: "sim", rotulo: "Sim" }, { valor: "nao", rotulo: "Não" }] : [],
    lista: tipo === "lista" || tipo === "consulta"
      ? { objeto: "proc", procedure: "", coluna: null, exibicao: "lista", parametros: {}, preenche: {} } : null,
    mostrarQuando: null, texto: tipo === "informativo" ? "Escreva aqui a orientação." : null,
    colunas: tipo === "tabela" ? [{ ...novoCampoSimples("Coluna 1"), id: "coluna_1" }] : [],
  };
}

function novoCampoSimples(rotulo: string): Campo {
  return {
    id: slug(rotulo), tipo: "texto", rotulo, ajuda: null, obrigatorio: false, somenteLeitura: false,
    padrao: null, largura: 1, opcoes: [], lista: null, mostrarQuando: null, texto: null, colunas: [],
  };
}

interface Props {
  processo: Processo;
  catalogo: ProcedureCatalogo[];
  idsComProblema: Set<string>;
  /** Levar até um campo apontado por um aviso. */
  foco?: Foco;
  aoMudar: (p: Processo) => void;
  /** Só ver (ex.: uma versão publicada): abre na pré-visualização, sem montar nem arrastar. */
  somenteVer?: boolean;
}

export default function EditorFormulario({ processo, catalogo, idsComProblema, foco, aoMudar, somenteVer = false }: Props) {
  const [modo, setModo] = useState<"montar" | "previa">(somenteVer ? "previa" : "montar");
  const [sel, setSel] = useState<Caminho | null>(null);
  const [idsNovos, setIdsNovos] = useState<Set<string>>(new Set());
  const [passoPrevia, setPassoPrevia] = useState(0);
  const passos = processo.formulario.passos;
  const [arrasto, setArrasto] = useState<Arrasto | null>(null);
  const [alvo, setAlvo] = useState<Arrasto | null>(null);
  /** Onde o componente arrastado vai cair: bloco e posição (antes do componente de índice `campo`). */
  const [destinoCampo, setDestinoCampo] = useState<Caminho | null>(null);

  // chaves estáveis de passos e seções, para animar a troca de lugar (passos e seções não têm id)
  const chaves = useRef<{ passos: string[]; secoes: string[][]; n: number }>({ passos: [], secoes: [], n: 0 });
  const k = chaves.current;
  const nova = () => `k${k.n++}`;
  k.passos.length = Math.min(k.passos.length, passos.length);
  k.secoes.length = Math.min(k.secoes.length, passos.length);
  passos.forEach((p, pi) => {
    k.passos[pi] ??= nova();
    const ss = (k.secoes[pi] ??= []);
    ss.length = Math.min(ss.length, p.secoes.length);
    p.secoes.forEach((_s, si) => { ss[si] ??= nova(); });
  });

  // um aviso apontou um campo: seleciona, rola até ele e pisca
  useEffect(() => {
    if (!foco?.n) return;
    setModo("montar");
    if (!foco.item) return;
    passos.forEach((passo, pi) => passo.secoes.forEach((secao, si) => secao.campos.forEach((c, ci) => {
      if (c.id !== foco.item) return;
      setSel({ passo: pi, secao: si, campo: ci });
      setPassoPrevia(pi);
      window.setTimeout(() => {
        const el = document.querySelector(`[data-campo="${CSS.escape(c.id)}"]`);
        el?.scrollIntoView({ behavior: "smooth", block: "center" });
        el?.classList.remove("piscar");
        void (el as HTMLElement | null)?.offsetWidth;
        el?.classList.add("piscar");
      }, 60);
    })));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [foco?.n]);

  // arrastando perto da borda da tela: a página rola junto
  useEffect(() => {
    if (!arrasto) return;
    let y = -1;
    let quadro = 0;
    const aoMover = (e: DragEvent) => { y = e.clientY; };
    const rolar = () => {
      const borda = 90;
      if (y >= 0 && y < borda) window.scrollBy(0, -Math.ceil((borda - y) / 4));
      else if (y > window.innerHeight - borda) window.scrollBy(0, Math.ceil((y - (window.innerHeight - borda)) / 4));
      quadro = requestAnimationFrame(rolar);
    };
    document.addEventListener("dragover", aoMover, true);
    quadro = requestAnimationFrame(rolar);
    return () => { document.removeEventListener("dragover", aoMover, true); cancelAnimationFrame(quadro); };
  }, [arrasto]);
  const [respostasPrevia, setRespostasPrevia] = useState<Respostas>({});
  const ids = new Set(todosCampos(processo).map((c) => c.id));

  const alterar = (fn: (p: Processo) => void) => {
    const copia = structuredClone(processo);
    fn(copia);
    aoMudar(copia);
  };

  const campoSel = sel ? passos[sel.passo]?.secoes[sel.secao]?.campos[sel.campo] : undefined;
  const mudarCampo = (m: Partial<Campo>) => {
    if (!sel || !campoSel) return;
    // campo criado nesta edição: o id (usado nas procedures e na exportação) segue a pergunta
    if (m.rotulo !== undefined && idsNovos.has(campoSel.id) && m.rotulo.trim()) {
      const outros = new Set([...ids].filter((i) => i !== campoSel.id));
      const novoId = idUnico(slug(m.rotulo), outros);
      if (novoId !== campoSel.id) {
        const renomeado = renomearCampo(processo, campoSel.id, novoId);
        const lista = renomeado.formulario.passos[sel.passo].secoes[sel.secao].campos;
        lista[sel.campo] = { ...lista[sel.campo], ...m, id: novoId };
        setIdsNovos((s) => new Set([...s].filter((i) => i !== campoSel.id)).add(novoId));
        aoMudar(renomeado);
        return;
      }
    }
    alterar((p) => {
      const lista = p.formulario.passos[sel.passo].secoes[sel.secao].campos;
      lista[sel.campo] = { ...lista[sel.campo], ...m };
    });
  };

  /** Leva o componente de `de` para a posição `para` (pode ser outro bloco ou outra aba). */
  const moverCampo = (de: Caminho, para: Caminho) => {
    const mesmoBloco = de.passo === para.passo && de.secao === para.secao;
    const posicao = mesmoBloco && de.campo < para.campo ? para.campo - 1 : para.campo;
    if (mesmoBloco && posicao === de.campo) return;
    alterar((p) => {
      const [campo] = p.formulario.passos[de.passo].secoes[de.secao].campos.splice(de.campo, 1);
      p.formulario.passos[para.passo].secoes[para.secao].campos.splice(posicao, 0, campo);
    });
    setSel({ passo: para.passo, secao: para.secao, campo: posicao });
    setPassoPrevia(para.passo);
  };

  const remover = (c: Caminho) => {
    alterar((p) => p.formulario.passos[c.passo].secoes[c.secao].campos.splice(c.campo, 1));
    setSel(null);
  };

  /** Componente novo nasce como texto curto; o tipo é escolhido depois, no painel "Componente". */
  const adicionarCampo = (passo: number, secao: number) => {
    const campos = passos[passo].secoes[secao].campos;
    const campo = { ...novoCampo("texto", ids), id: idUnico(slug("Novo componente"), ids), rotulo: "Novo componente" };
    setIdsNovos((s) => new Set(s).add(campo.id));
    alterar((p) => p.formulario.passos[passo].secoes[secao].campos.push(campo));
    setSel({ passo, secao, campo: campos.length });
    setPassoPrevia(passo);
  };

  const aceita = (a: Arrasto) =>
    arrasto !== null && arrasto.tipo === a.tipo && arrasto.passo === (a.tipo === "secao" ? a.passo : arrasto.passo)
    && !(arrasto.tipo === "passo" ? arrasto.passo === a.passo : arrasto.tipo === "secao" && a.tipo === "secao" && arrasto.secao === a.secao);
  const ehAlvo = (a: Arrasto) =>
    alvo !== null && alvo.tipo === a.tipo && alvo.passo === a.passo
    && (a.tipo === "passo" || (alvo.tipo === "secao" && alvo.secao === a.secao));
  const fimArrasto = () => { setArrasto(null); setAlvo(null); setDestinoCampo(null); };
  const soltar = (a: Arrasto) => {
    if (!arrasto || !aceita(a)) return fimArrasto();
    alterar((p) => {
      if (arrasto.tipo === "passo") {
        moverItem(p.formulario.passos, arrasto.passo, a.passo);
        moverItem(k.passos, arrasto.passo, a.passo);
        moverItem(k.secoes, arrasto.passo, a.passo);
      } else if (a.tipo === "secao") {
        moverItem(p.formulario.passos[a.passo].secoes, arrasto.secao, a.secao);
        moverItem(k.secoes[a.passo], arrasto.secao, a.secao);
      }
    });
    setSel(null);
    if (arrasto.tipo === "passo") setPassoPrevia(0);
    fimArrasto();
  };
  /** Eventos de quem recebe o arrasto (passo ou seção). */
  const recebe = (a: Arrasto) => ({
    onDragOver: (e: React.DragEvent) => {
      if (arrasto?.tipo === "campo" && a.tipo === "secao") { // componente sobre o bloco (fora da lista): vai para o fim
        e.preventDefault();
        e.stopPropagation();
        e.dataTransfer.dropEffect = "move";
        const fim = passos[a.passo].secoes[a.secao].campos.length;
        if (destinoCampo?.passo !== a.passo || destinoCampo.secao !== a.secao || destinoCampo.campo !== fim)
          setDestinoCampo({ passo: a.passo, secao: a.secao, campo: fim });
        return;
      }
      if (!arrasto || arrasto.tipo !== a.tipo) return; // deixa o passo de fora tratar
      e.stopPropagation();
      if (!aceita(a)) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "move";
      if (!ehAlvo(a)) setAlvo(a);
    },
    onDrop: (e: React.DragEvent) => {
      if (arrasto?.tipo === "campo" && a.tipo === "secao") {
        e.preventDefault();
        e.stopPropagation();
        if (destinoCampo) moverCampo(arrasto, destinoCampo);
        return fimArrasto();
      }
      if (!arrasto || arrasto.tipo !== a.tipo) return;
      e.preventDefault();
      e.stopPropagation();
      soltar(a);
    },
  });
  /** A alça: arrasta o bloco inteiro (`bloco` é o elemento que aparece como imagem). */
  const alca = (a: Arrasto, rotulo: string) => ({
    draggable: true,
    title: "Arraste para mudar a ordem",
    "aria-label": rotulo,
    onDragStart: (e: React.DragEvent<HTMLSpanElement>) => {
      e.stopPropagation();
      e.dataTransfer.effectAllowed = "move";
      e.dataTransfer.setData("text/plain", rotulo);
      const bloco = e.currentTarget.closest(a.tipo === "passo" ? ".bloco-passo" : a.tipo === "secao" ? ".bloco-secao" : ".item-previa, li");
      if (bloco) e.dataTransfer.setDragImage(bloco, 16, 16);
      setArrasto(a);
    },
    onDragEnd: fimArrasto,
  });
  const classeArrasto = (a: Arrasto) => {
    const origem = arrasto !== null && arrasto.tipo === a.tipo && arrasto.passo === a.passo
      && (a.tipo === "passo" || (arrasto.tipo === "secao" && arrasto.secao === a.secao));
    return `${origem ? " arrastando" : ""}${ehAlvo(a) && aceita(a) ? " alvo-arrasto" : ""}`;
  };

  /** Pré-visualização: muda a largura arrastando a borda direita (encaixa em 1/3, 1/2, 2/3 ou inteira). */
  const [redim, setRedim] = useState<{ id: string; largura: number } | null>(null);
  const redimensionar = (e: React.PointerEvent<HTMLElement>, c: Campo, caminho: Caminho) => {
    e.preventDefault();
    e.stopPropagation();
    const item = e.currentTarget.closest(".item-previa") as HTMLElement | null;
    const grade = item?.parentElement;
    if (!item || !grade) return;
    const gap = parseFloat(getComputedStyle(grade).columnGap) || 0;
    const coluna = (grade.clientWidth + gap) / 6;
    const esquerda = item.getBoundingClientRect().left;
    let atual = c.largura;
    const mover = (ev: PointerEvent) => {
      const colunas = (ev.clientX - esquerda + gap) / coluna;
      const span = [2, 3, 4, 6].reduce((a, b) => (Math.abs(b - colunas) < Math.abs(a - colunas) ? b : a));
      atual = LARGURA_DO_SPAN[span];
      setRedim({ id: c.id, largura: atual });
    };
    const soltar = () => {
      window.removeEventListener("pointermove", mover);
      document.body.style.cursor = "";
      setRedim(null);
      if (atual !== c.largura)
        alterar((p) => { p.formulario.passos[caminho.passo].secoes[caminho.secao].campos[caminho.campo].largura = atual; });
    };
    document.body.style.cursor = "ew-resize";
    window.addEventListener("pointermove", mover);
    window.addEventListener("pointerup", soltar, { once: true });
  };

  const buscarOpcoes = (campo: Campo, valores: Record<string, string>) =>
    api.opcoesPrevia(processo.codigo, campo, valores);

  const camposPrevia = passos[passoPrevia]?.secoes ?? [];
  // valores padrão como o usuário veria (o sistema troca $solicitante e $hoje de verdade)
  const sistema: Record<string, string> = {
    "$solicitante.login": "(login de quem pedir)",
    "$solicitante.nome": "(nome de quem pedir)",
    "$hoje": new Date().toISOString().slice(0, 10),
  };
  const padroes: Respostas = Object.fromEntries(
    todosCampos(processo)
      .filter((c) => c.padrao !== null && c.padrao !== undefined && c.padrao !== "")
      .map((c) => [c.id, typeof c.padrao === "string" ? (sistema[c.padrao] ?? c.padrao) : c.padrao]),
  );
  // regras de valor automático que dependem de respostas que já vêm marcadas
  const respostasVisao: Respostas = aplicarValores(todosCampos(processo), { ...padroes, ...respostasPrevia }, Object.keys(padroes));

  return (
    <div className="flex flex-col gap-4">
    <div hidden={somenteVer}>
      <Segmentado<"montar" | "previa"> rotulo="Modo do formulário" valor={modo} aoMudar={setModo}
        opcoes={[
          { valor: "montar", rotulo: <span className="inline-flex items-center gap-1.5"><PencilRuler className="size-4" /> Montar</span> },
          { valor: "previa", rotulo: <span className="inline-flex items-center gap-1.5"><Eye className="size-4" /> Pré-visualização</span> },
        ]} />
    </div>
    {modo === "montar" ? (
    <div className="editor-form">
      {/* ---------- estrutura ---------- */}
      <section className="cartao coluna-estrutura" aria-label="Estrutura do formulário">
        <h2>Estrutura</h2>
        {passos.map((passo, pi) => (
          <motion.div key={k.passos[pi]} layout="position" transition={MOLA} className={`bloco-passo${classeArrasto({ tipo: "passo", passo: pi })}`} {...recebe({ tipo: "passo", passo: pi })}>
            <div className="linha-titulo">
              {passos.length > 1 && (
                <span className="alca-arrasto" {...alca({ tipo: "passo", passo: pi }, `Arrastar aba ${pi + 1}`)}>
                  <GripVertical className="size-4" />
                </span>
              )}
              <span className="rotulo-aba">Aba {pi + 1}</span>
              <input className="titulo-aba-input" aria-label={`Título da aba ${pi + 1}`} placeholder="Título da aba (ex.: Dados do pedido)" value={passo.titulo}
                onChange={(e) => alterar((p) => { p.formulario.passos[pi].titulo = e.target.value; })} />
              {passos.length > 1 && (
                <button type="button" className="inline-flex size-9 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive" title="Remover aba" aria-label={`Remover aba ${pi + 1}`}
                  onClick={() => { k.passos.splice(pi, 1); k.secoes.splice(pi, 1); alterar((p) => p.formulario.passos.splice(pi, 1)); setSel(null); setPassoPrevia(0); }}>
                  <Trash2 className="size-4" />
                </button>
              )}
            </div>
            {passo.secoes.map((secao, si) => (
              <motion.div key={k.secoes[pi][si]} layout="position" transition={MOLA} className={`bloco-secao${classeArrasto({ tipo: "secao", passo: pi, secao: si })}`}
                {...recebe({ tipo: "secao", passo: pi, secao: si })}>
                <div className="linha-titulo">
                  {passo.secoes.length > 1 && (
                    <span className="alca-arrasto" {...alca({ tipo: "secao", passo: pi, secao: si }, `Arrastar bloco ${si + 1} da aba ${pi + 1}`)}>
                      <GripVertical className="size-3.5" />
                    </span>
                  )}
                  <span className="rotulo-bloco" title={`Bloco ${si + 1} da aba ${pi + 1}`}>Bloco {si + 1}</span>
                  <input className="titulo-bloco-input" placeholder="Título do bloco (opcional)" aria-label={`Título do bloco ${si + 1}`}
                    value={secao.titulo ?? ""}
                    onChange={(e) => alterar((p) => { p.formulario.passos[pi].secoes[si].titulo = e.target.value || null; })} />
                  {passo.secoes.length > 1 && (
                    <button type="button" className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive" title="Remover bloco" aria-label={`Remover bloco ${si + 1} da aba ${pi + 1}`}
                      onClick={() => { k.secoes[pi].splice(si, 1); alterar((p) => p.formulario.passos[pi].secoes.splice(si, 1)); setSel(null); }}>
                      <Trash2 className="size-3.5" />
                    </button>
                  )}
                </div>
                <ul className="lista-campos-editor">
                  {secao.campos.map((c, ci) => {
                    const caminho = { passo: pi, secao: si, campo: ci };
                    const ativo = sel?.passo === pi && sel.secao === si && sel.campo === ci;
                    const origem = arrasto?.tipo === "campo" && arrasto.passo === pi && arrasto.secao === si && arrasto.campo === ci;
                    const linhaAntes = destinoCampo?.passo === pi && destinoCampo.secao === si && destinoCampo.campo === ci;
                    const linhaDepois = destinoCampo?.passo === pi && destinoCampo.secao === si && destinoCampo.campo === ci + 1 && ci === secao.campos.length - 1;
                    return (
                      <motion.li key={c.id} data-campo={c.id} layout="position" transition={{ type: "spring", stiffness: 500, damping: 38 }}
                        className={`relative${ativo ? " ativo" : ""}${idsComProblema.has(c.id) ? " com-problema" : ""}${origem ? " arrastando" : ""}`}
                        style={{ overflow: "visible" }}
                        onDragOver={(e) => {
                          if (arrasto?.tipo !== "campo") return;
                          e.preventDefault();
                          e.stopPropagation();
                          e.dataTransfer.dropEffect = "move";
                          const caixa = e.currentTarget.getBoundingClientRect();
                          const pos = e.clientY < caixa.top + caixa.height / 2 ? ci : ci + 1;
                          if (destinoCampo?.passo !== pi || destinoCampo.secao !== si || destinoCampo.campo !== pos)
                            setDestinoCampo({ passo: pi, secao: si, campo: pos });
                        }}
                        onDrop={(e) => {
                          if (arrasto?.tipo !== "campo") return;
                          e.preventDefault();
                          e.stopPropagation();
                          if (destinoCampo) moverCampo(arrasto, destinoCampo);
                          fimArrasto();
                        }}>
                        {linhaAntes && <span aria-hidden="true" className="pointer-events-none absolute -top-[5px] right-1 left-1 h-0.5 rounded-full bg-primary" />}
                        {linhaDepois && <span aria-hidden="true" className="pointer-events-none absolute right-1 -bottom-[5px] left-1 h-0.5 rounded-full bg-primary" />}
                        <span className="alca-arrasto self-center" {...alca({ tipo: "campo", ...caminho }, `Arrastar ${c.rotulo}`)}>
                          <GripVertical className="size-3.5" />
                        </span>
                        <button type="button" className="item-campo" onClick={() => { setSel(caminho); setPassoPrevia(pi); }}>
                          <span>{c.rotulo}{c.obrigatorio && " *"}</span>
                          <span className="legenda">{ROTULO_TIPO[c.tipo]}{c.mostrarQuando ? " · condicional" : ""}</span>
                        </button>
                        <span className="acoes-item">
                          <button type="button" aria-label={`Remover ${c.rotulo}`} onClick={() => remover(caminho)}><X className="size-3.5" /></button>
                        </span>
                      </motion.li>
                    );
                  })}
                  {secao.campos.length === 0 && destinoCampo?.passo === pi && destinoCampo.secao === si && (
                    <li aria-hidden="true" className="h-10 rounded-lg border-2 border-dashed border-primary/50 bg-primary/5" />
                  )}
                </ul>
                <button type="button" onClick={() => adicionarCampo(pi, si)}
                  className="flex h-9 w-full items-center justify-center gap-1.5 rounded-lg border border-dashed border-border bg-card text-[13px] font-medium text-muted-foreground transition-all hover:border-primary/50 hover:bg-primary/5 hover:text-primary">
                  <Plus className="size-3.5" /> Adicionar componente
                </button>
              </motion.div>
            ))}
            <button type="button" className="inline-flex h-7 items-center gap-1 self-start rounded-md border border-dashed border-border bg-card px-2.5 text-xs font-medium text-muted-foreground transition-all hover:border-primary/50 hover:bg-primary/5 hover:text-primary" onClick={() =>
              alterar((p) => p.formulario.passos[pi].secoes.push({ titulo: null, campos: [] }))}>
              <Plus className="size-3.5" /> Adicionar bloco
            </button>
          </motion.div>
        ))}
        <button type="button" className="flex h-11 w-full items-center justify-center gap-2 rounded-xl border-2 border-dashed border-border text-sm font-semibold text-muted-foreground transition-all hover:border-primary/50 hover:bg-primary/5 hover:text-primary"
          onClick={() => alterar((p) => p.formulario.passos.push({ titulo: "", secoes: [{ titulo: null, campos: [] }] }))}>
          <Plus className="size-4" /> Adicionar aba
        </button>
      </section>

      {/* ---------- propriedades ---------- */}
      <section className="cartao coluna-propriedades" aria-label="Propriedades do campo">
        <h2>Componente</h2>
        {!campoSel ? (
          <p className="legenda">Selecione um componente na estrutura para editar.</p>
        ) : (
          <PropriedadesCampo campo={campoSel} processo={processo} catalogo={catalogo} aoMudar={mudarCampo} />
        )}
      </section>
    </div>
    ) : (
      /* ---------- pré-visualização ---------- */
      <section className="cartao coluna-previa mx-auto w-full max-w-4xl" aria-label="Pré-visualização">
        <div className="cabecalho-cartao">
          <h2>{somenteVer ? "Formulário" : "Pré-visualização"}</h2>
          <span className="legenda">{somenteVer ? "como o usuário vê" : "como o usuário verá · passe o mouse num componente para arrastar ou mudar a largura"}</span>
        </div>
        <div className="abas-previa" role="tablist">
          {passos.map((p, i) => (
            <button key={i} type="button" role="tab" aria-selected={i === passoPrevia}
              className={i === passoPrevia ? "ativa" : ""} onClick={() => setPassoPrevia(i)}>
              {i + 1}. {p.titulo || `Aba ${i + 1}`}
            </button>
          ))}
        </div>
        {camposPrevia.map((secao, si) => {
          const visiveis = secao.campos.filter((c) => visivel(c, respostasVisao));
          if (!visiveis.length) return null;
          return (
            <div key={si} className="secao-previa">
              {secao.titulo && <h3 className="titulo-secao">{secao.titulo}</h3>}
              <div className="grade-form"
                onDragOver={(e) => {
                  // solto no espaço vazio do bloco: vai para o fim
                  if (arrasto?.tipo !== "campo") return;
                  e.preventDefault();
                  e.dataTransfer.dropEffect = "move";
                  const fim = secao.campos.length;
                  if (destinoCampo?.passo !== passoPrevia || destinoCampo.secao !== si || destinoCampo.campo !== fim)
                    setDestinoCampo({ passo: passoPrevia, secao: si, campo: fim });
                }}
                onDrop={(e) => {
                  if (arrasto?.tipo !== "campo") return;
                  e.preventDefault();
                  if (destinoCampo) moverCampo(arrasto, destinoCampo);
                  fimArrasto();
                }}>
                {visiveis.map((c, vi) => {
                  const ci = secao.campos.indexOf(c);
                  const caminho = { passo: passoPrevia, secao: si, campo: ci };
                  const largura = redim?.id === c.id ? redim.largura : c.largura;
                  const destinoAqui = destinoCampo?.passo === passoPrevia && destinoCampo.secao === si;
                  const proximo = visiveis[vi + 1] ? secao.campos.indexOf(visiveis[vi + 1]) : -1;
                  const antes = destinoAqui && destinoCampo.campo === ci;
                  // a linha fica depois deste só quando o próximo visível não a mostra antes dele
                  const depois = destinoAqui && destinoCampo.campo === ci + 1 && proximo !== ci + 1;
                  const origem = arrasto?.tipo === "campo" && arrasto.passo === passoPrevia && arrasto.secao === si && arrasto.campo === ci;
                  return (
                    <motion.div key={c.id} layout="position" transition={MOLA}
                      className={`campo-form largura-${largura} item-previa group/item relative${origem ? " opacity-40" : ""}`}
                      onDragOver={(e) => {
                        if (arrasto?.tipo !== "campo") return;
                        e.preventDefault();
                        e.stopPropagation();
                        e.dataTransfer.dropEffect = "move";
                        const caixa = e.currentTarget.getBoundingClientRect();
                        const pos = e.clientX < caixa.left + caixa.width / 2 ? ci : ci + 1;
                        if (!destinoAqui || destinoCampo.campo !== pos) setDestinoCampo({ passo: passoPrevia, secao: si, campo: pos });
                      }}
                      onDrop={(e) => {
                        if (arrasto?.tipo !== "campo") return;
                        e.preventDefault();
                        e.stopPropagation();
                        if (destinoCampo) moverCampo(arrasto, destinoCampo);
                        fimArrasto();
                      }}>
                      {/* contorno ao passar o mouse (e enquanto muda a largura) */}
                      {!somenteVer && <>
                      <span aria-hidden="true" className={`pointer-events-none absolute -inset-2 rounded-xl border border-dashed transition-colors ${redim?.id === c.id ? "border-primary" : "border-transparent group-hover/item:border-primary/40"}`} />
                      {antes && <span aria-hidden="true" className="pointer-events-none absolute -left-3 top-0 bottom-0 w-0.5 rounded-full bg-primary" />}
                      {depois && <span aria-hidden="true" className="pointer-events-none absolute -right-3 top-0 bottom-0 w-0.5 rounded-full bg-primary" />}
                      <span className="alca-arrasto absolute top-0 -left-[22px] z-10 flex size-6 items-center justify-center rounded-md border border-border bg-card text-muted-foreground opacity-0 shadow-sm transition-opacity group-hover/item:opacity-100 focus-visible:opacity-100"
                        {...alca({ tipo: "campo", ...caminho }, `Arrastar ${c.rotulo}`)}>
                        <GripVertical className="size-3.5" />
                      </span>
                      <span role="separator" aria-orientation="vertical" aria-label={`Largura de ${c.rotulo}: ${NOME_LARGURA[largura]}`}
                        title="Arraste para mudar a largura"
                        onPointerDown={(e) => redimensionar(e, c, caminho)}
                        className="absolute top-1/2 -right-3 z-10 flex h-8 w-2 -translate-y-1/2 cursor-ew-resize items-center justify-center rounded-full border border-border bg-card opacity-0 shadow-sm transition-opacity group-hover/item:opacity-100 hover:border-primary hover:bg-primary/10">
                        <span className="h-4 w-px bg-muted-foreground/60" />
                      </span>
                      </>}
                      {(redim?.id === c.id) && (
                        <span className="pointer-events-none absolute -top-3 right-2 z-10 rounded-md bg-primary px-1.5 py-0.5 text-[11px] font-semibold text-primary-foreground shadow-sm">
                          {NOME_LARGURA[largura]}
                        </span>
                      )}
                      <CampoFormulario codigo={processo.codigo} campo={{ ...c, largura }} respostas={respostasVisao}
                        buscarOpcoes={buscarOpcoes} buscarConsulta={(campo, v) => api.consultaPrevia(processo.codigo, campo, v)}
                        aoMudar={(id, valor, extras) => setRespostasPrevia((r) => {
                          const novo = { ...padroes, ...r, [id]: valor };
                          const mudaram = [id];
                          if (c.lista && extras) for (const [col, dest] of Object.entries(c.lista.preenche)) if (dest) { novo[dest] = extras[col] ?? ""; mudaram.push(dest); }
                          return aplicarValores(todosCampos(processo), novo, mudaram);
                        })} />
                    </motion.div>
                  );
                })}
              </div>
            </div>
          );
        })}
        {camposPrevia.every((s) => s.campos.length === 0) && <div className="vazio">Esta aba ainda não tem campos.</div>}
        {/* como no formulário de verdade: voltar e próximo em cada aba */}
        <div className="mt-2 flex items-center gap-3 border-t border-border pt-4">
          {passoPrevia > 0 && (
            <button type="button" onClick={() => setPassoPrevia(passoPrevia - 1)}
              className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-border bg-card px-4 text-sm font-medium transition-colors hover:bg-muted">
              <ArrowLeft className="size-4" /> Voltar
            </button>
          )}
          <span className="ml-auto text-xs text-muted-foreground">Aba {passoPrevia + 1} de {passos.length}</span>
          <button type="button" onClick={() => setPassoPrevia(Math.min(passoPrevia + 1, passos.length - 1))}
            disabled={passoPrevia >= passos.length - 1}
            title={passoPrevia >= passos.length - 1 ? "Na última aba o usuário vai para o Resumo e envia" : undefined}
            className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-primary px-4 text-sm font-medium text-primary-foreground shadow-xs transition-colors hover:bg-primary/90 disabled:opacity-50">
            Continuar <ArrowRight className="size-4" />
          </button>
        </div>
      </section>
    )}
    </div>
  );
}

function PropriedadesCampo({ campo, processo, catalogo, aoMudar }: {
  campo: Campo;
  processo: Processo;
  catalogo: ProcedureCatalogo[];
  aoMudar: (m: Partial<Campo>) => void;
}) {
  const outros = todosCampos(processo).filter((c) => c.id !== campo.id && c.tipo !== "informativo");
  // colunas da tabela de itens: só procedures de lista sem parâmetros
  const procsLista = catalogo.filter((p) => p.tipo === "lista" && (p.objeto ?? "proc") === "proc");

  return (
    <div className="propriedades">
      <label className="campo">
        Nome do componente
        <input value={campo.rotulo} onChange={(e) => aoMudar({ rotulo: e.target.value })} />
      </label>
      <div className="linha-dupla">
        <label className="campo">
          Tipo do componente
          <select value={campo.tipo === "consulta" ? "lista" : campo.tipo} onChange={(e) => {
            const tipo = e.target.value as TipoCampo;
            const base = novoCampo(tipo, new Set());
            aoMudar({ tipo, opcoes: campo.opcoes.length ? campo.opcoes : base.opcoes, lista: campo.lista ?? base.lista,
              colunas: campo.colunas.length ? campo.colunas : base.colunas, texto: campo.texto ?? base.texto,
              // tabela e texto informativo ocupam a linha inteira (se ainda estava no tamanho padrão)
              largura: base.largura === 3 && campo.largura === 1 ? 3 : campo.largura,
              // formato só no texto curto e no número (no número, só com 0)
              mascara: tipo === "texto" || (tipo === "numero" && !/[A*]/.test(campo.mascara ?? "")) ? campo.mascara : null });
          }}>
            {TIPOS.map((t) => <option key={t.tipo} value={t.tipo}>{t.rotulo}</option>)}
          </select>
        </label>
        <label className="campo">
          Largura
          <select value={campo.largura} onChange={(e) => aoMudar({ largura: Number(e.target.value) })}>
            <option value={1}>1/3</option><option value={4}>1/2</option><option value={2}>2/3</option><option value={3}>Inteira</option>
          </select>
        </label>
      </div>
      {(campo.tipo === "texto" || campo.tipo === "numero") && <FormatoTexto key={`${campo.id}-${campo.tipo}`} campo={campo} aoMudar={aoMudar} />}
      {campo.tipo === "data" && <LimitesData key={campo.id} campo={campo} aoMudar={aoMudar} />}
      {campo.tipo === "consulta" ? (
        <>
          <label className="campo">
            <span>Descrição <span className="legenda">(opcional)</span></span>
            <input value={campo.ajuda ?? ""} onChange={(e) => aoMudar({ ajuda: e.target.value || null })} />
          </label>
          {/* botão obrigatório: a pessoa precisa apertar antes de seguir */}
          <div className="opcoes opcoes-linha">
            <label className="opcao">
              <input type="checkbox" checked={campo.obrigatorio} onChange={(e) => aoMudar({ obrigatorio: e.target.checked })} />
              Obrigatório apertar
            </label>
          </div>
        </>
      ) : campo.tipo === "informativo" ? (
        <label className="campo">
          Texto
          <textarea rows={4} value={campo.texto ?? ""} onChange={(e) => aoMudar({ texto: e.target.value })} />
        </label>
      ) : (
        <>
          <label className="campo">
            <span>Descrição <span className="legenda">(opcional)</span></span>
            <input value={campo.ajuda ?? ""} onChange={(e) => aoMudar({ ajuda: e.target.value || null })} />
          </label>
          <div className="opcoes opcoes-linha">
            <label className="opcao">
              <input type="checkbox" checked={campo.obrigatorio} onChange={(e) => aoMudar({ obrigatorio: e.target.checked })} />
              Obrigatório
            </label>
            <label className="opcao">
              <input type="checkbox" checked={campo.somenteLeitura} onChange={(e) => aoMudar({ somenteLeitura: e.target.checked })} />
              Somente leitura
            </label>
          </div>
        </>
      )}

      {(campo.tipo === "escolha_unica" || campo.tipo === "escolha_multipla") && (
        <label className="campo">
          <span>Opções <span className="legenda">(uma por linha)</span></span>
          <textarea rows={4} value={campo.opcoes.map((o) => o.rotulo).join("\n")}
            onChange={(e) => aoMudar({
              opcoes: e.target.value.split("\n").map((linha) => {
                const existente = campo.opcoes.find((o) => o.rotulo === linha);
                return existente ?? { valor: slug(linha, "opcao"), rotulo: linha };
              }),
            })} />
        </label>
      )}

      {campo.tipo === "escolha_unica" && (
        <label className="campo">
          <span>Já vem marcada <span className="legenda">(opcional)</span></span>
          <select value={typeof campo.padrao === "string" ? campo.padrao : ""}
            onChange={(e) => aoMudar({ padrao: e.target.value || null })}>
            <option value="">Nenhuma</option>
            {campo.opcoes.filter((o) => o.rotulo.trim()).map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
          </select>
        </label>
      )}

      {campo.tipo === "escolha_multipla" && (
        <div className="campo">
          <span>Já vêm marcadas <span className="legenda">(opcional)</span></span>
          <div className="opcoes opcoes-linha">
            {campo.opcoes.filter((o) => o.rotulo.trim()).map((o) => {
              const marcadas = Array.isArray(campo.padrao) ? (campo.padrao as string[]) : [];
              return (
                <label key={o.valor} className="opcao">
                  <input type="checkbox" checked={marcadas.includes(o.valor)} onChange={(e) => {
                    const novas = e.target.checked ? [...marcadas, o.valor] : marcadas.filter((v) => v !== o.valor);
                    aoMudar({ padrao: novas.length ? novas : null });
                  }} />
                  {o.rotulo}
                </label>
              );
            })}
          </div>
        </div>
      )}

      {(campo.tipo === "consulta" || campo.tipo === "lista") && campo.lista && (
        <ConfigObjeto key={campo.id} campo={campo} outros={outros} catalogo={catalogo} aoMudar={aoMudar} />
      )}

      {campo.tipo === "tabela" && (
        <fieldset className="grupo-campos">
          <legend>Colunas</legend>
          {campo.colunas.map((col, i) => (
            <div key={i} className="linha-coluna">
              <input aria-label={`Nome da coluna ${i + 1}`} value={col.rotulo}
                onChange={(e) => aoMudar({ colunas: campo.colunas.map((c, j) => j === i ? { ...c, rotulo: e.target.value, id: slug(e.target.value, "coluna") } : c) })} />
              <select aria-label={`Tipo da coluna ${i + 1}`} value={col.tipo === "lista" ? `lista:${col.lista?.procedure ?? ""}` : col.tipo}
                onChange={(e) => {
                  const v = e.target.value;
                  aoMudar({ colunas: campo.colunas.map((c, j) => j !== i ? c : v.startsWith("lista:")
                    ? { ...c, tipo: "lista", lista: { objeto: "proc", procedure: v.slice(6), parametros: {}, preenche: {} } }
                    : { ...c, tipo: v as TipoCampo, lista: null }) });
                }}>
                <option value="texto">Texto</option>
                <option value="numero">Número</option>
                {procsLista.filter((p) => p.parametros.length === 0).map((p) => (
                  <option key={p.nome} value={`lista:${p.nome}`}>Lista: {p.nome}</option>
                ))}
              </select>
              <label className="opcao">
                <input type="checkbox" checked={col.obrigatorio}
                  onChange={(e) => aoMudar({ colunas: campo.colunas.map((c, j) => j === i ? { ...c, obrigatorio: e.target.checked } : c) })} />
                Obrig.
              </label>
              <button type="button" className="botao-link" aria-label={`Remover coluna ${i + 1}`}
                onClick={() => aoMudar({ colunas: campo.colunas.filter((_, j) => j !== i) })}>✕</button>
            </div>
          ))}
          <button type="button" className="botao-link" onClick={() =>
            aoMudar({ colunas: [...campo.colunas, novoCampoSimples(`Coluna ${campo.colunas.length + 1}`)] })}>
            + Coluna
          </button>
        </fieldset>
      )}

      <h3 className="mt-1 text-sm font-semibold text-foreground">Condições</h3>
      <EditorCondicoes valor={campo.mostrarQuando} outros={outros} aoMudar={(c) => aoMudar({ mostrarQuando: c })} />
      {TIPOS_COM_VALOR.has(campo.tipo) && (
        <EditorValores campo={campo} outros={outros} aoMudar={(v) => aoMudar({ valoresPorCondicao: v })} />
      )}
    </div>
  );
}

type Aparencia = Exibicao | "botao";
const APARENCIAS: { valor: Aparencia; rotulo: string }[] = [
  { valor: "lista", rotulo: "Lista" },
  { valor: "texto", rotulo: "Texto" },
  { valor: "numero", rotulo: "Número" },
  { valor: "botao", rotulo: "Botão" },
];
const OBJETOS: { valor: TipoObjeto; rotulo: string; nome: string }[] = [
  { valor: "proc", rotulo: "Proc", nome: "proc" },
  { valor: "view", rotulo: "View", nome: "view" },
  { valor: "tabela", rotulo: "Tabela", nome: "tabela" },
  { valor: "funcao", rotulo: "Função", nome: "função" },
];
const leParametros = (o: TipoObjeto) => o === "proc" || o === "funcao";

/**
 * Objeto de banco de dados: como aparece (lista, texto, número ou botão) e de onde lê.
 * View e tabela: só o nome e a coluna. Proc e função: também a entrada (IN, parâmetros) e a
 * saída (OUT, colunas devolvidas), cada uma ligada a um componente do formulário.
 */
function ConfigObjeto({ campo, outros, catalogo, aoMudar }: {
  campo: Campo;
  outros: Campo[];
  catalogo: ProcedureCatalogo[];
  aoMudar: (m: Partial<Campo>) => void;
}) {
  const fonte = campo.lista!;
  const objeto = fonte.objeto ?? "proc";
  const botao = campo.tipo === "consulta";
  const aparencia: Aparencia = botao ? "botao" : fonte.exibicao ?? "lista";
  const nomeObjeto = OBJETOS.find((o) => o.valor === objeto)!.nome;
  // só o que o formulário pode ler; as procs que gravam ficam na Automação do fluxo
  const disponiveis = catalogo.filter((p) => (p.objeto ?? "proc") === objeto && (p.tipo === "lista" || p.tipo === "consulta"));
  const escolhido = disponiveis.find((p) => p.nome === fonte.procedure);
  const colunas = escolhido?.colunas ?? [];
  const padraoIdRotulo = aparencia === "lista" && colunas.includes("id") && colunas.includes("rotulo");
  const componentes = outros.filter((c) => c.tipo !== "tabela" && c.tipo !== "consulta");
  const mudar = (m: Partial<FonteLista>) => aoMudar({ lista: { ...fonte, ...m } });

  const trocarAparencia = (a: Aparencia) => {
    if (a === "botao") {
      // o botão chama uma proc ou função (view e tabela não recebem nada para consultar)
      const manter = leParametros(objeto);
      aoMudar({ tipo: "consulta", obrigatorio: false, somenteLeitura: false,
        lista: manter ? { ...fonte, coluna: null, exibicao: "lista" }
          : { objeto: "proc", procedure: "", coluna: null, exibicao: "lista", parametros: {}, preenche: {} } });
    } else {
      // texto e número já vêm marcados como somente leitura (dá para desmarcar)
      aoMudar({ tipo: "lista", lista: { ...fonte, exibicao: a },
        ...(a !== "lista" && aparencia !== "texto" && aparencia !== "numero" && { somenteLeitura: true }) });
    }
  };
  const trocarObjeto = (o: TipoObjeto) => {
    if (o !== objeto) mudar({ objeto: o, procedure: "", coluna: null, parametros: {}, preenche: {}, filtros: [] });
  };
  // o nome é digitado; a busca é nas Fontes de dados (catálogo), sem diferença de maiúsculas
  const [nomeDigitado, setNomeDigitado] = useState(fonte.procedure);
  useEffect(() => {
    if (fonte.procedure.toLowerCase() !== nomeDigitado.trim().toLowerCase()) setNomeDigitado(fonte.procedure);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fonte.procedure]);
  const achado = (nome: string) => catalogo.find((p) => p.nome.toLowerCase() === nome.trim().toLowerCase());
  const digitar = (texto: string) => {
    setNomeDigitado(texto);
    const p = achado(texto);
    if (p && disponiveis.includes(p)) {
      if (p.nome !== fonte.procedure) escolher(p.nome); // achou: traz colunas e parâmetros
    } else if (fonte.procedure || escolhido) {
      // não achou: guarda o que foi digitado e limpa a configuração do objeto anterior
      mudar({ procedure: texto.trim(), coluna: null, parametros: {}, preenche: {}, filtros: [] });
    }
  };
  const busca: { ok: boolean; texto: string } | null = (() => {
    if (!nomeDigitado.trim()) return null;
    if (escolhido) return { ok: true, texto: `Encontrada nas Fontes de dados: ${escolhido.descricao}` };
    const p = achado(nomeDigitado);
    if (!p) return { ok: false, texto: `Não encontrada nas Fontes de dados. Confira o nome ou peça para a TI liberar a ${nomeObjeto}.` };
    if (p.tipo !== "lista" && p.tipo !== "consulta")
      return { ok: false, texto: `${p.nome} grava dados: use na Automação do fluxo, não no formulário.` };
    const tipoReal = OBJETOS.find((o) => o.valor === (p.objeto ?? "proc"))!;
    return { ok: false, texto: `${p.nome} é uma ${tipoReal.nome}: troque em “Buscar em” para ${tipoReal.rotulo}.` };
  })();
  const escolher = (nome: string) => {
    const p = disponiveis.find((x) => x.nome === nome);
    const cols = p?.colunas ?? [];
    // liga sozinho: parâmetros ao campo de nome mais parecido; o que ela devolve só ao campo
    // de nome igual (o resto a TI escolhe), para não preencher o campo errado
    const igual = (a: string) => a.toLowerCase().replace(/[^a-z0-9]/g, "");
    const parametros = p && leParametros(objeto) ? ligarParametros(p.parametros, componentes) : {};
    // a saída nunca vai para um componente que é entrada (apagaria o que a pessoa escolheu)
    const entradas = new Set(Object.values(parametros));
    const preenche = leParametros(objeto) ? Object.fromEntries(cols.flatMap((col) => {
      const alvo = componentes.find((c) => igual(c.id) === igual(col) && !entradas.has(c.id));
      return alvo ? [[col, alvo.id]] : [];
    })) : {};
    const comIdRotulo = aparencia === "lista" && cols.includes("id") && cols.includes("rotulo");
    const coluna = botao || comIdRotulo ? null : cols.find((c) => !/^(id|codigo)$/i.test(c)) ?? cols[0] ?? null;
    mudar({ procedure: nome, coluna, preenche, parametros, filtros: [] });
  };

  return (
    <section className="flex flex-col gap-3 rounded-xl border border-border bg-muted/30 p-4">
      <h3 className="text-base font-semibold">Configuração do objeto</h3>
      <div className="flex flex-col gap-1.5">
        <span className="text-sm font-medium">Como aparece</span>
        <Segmentado<Aparencia> rotulo="Como aparece" valor={aparencia} aoMudar={trocarAparencia} opcoes={APARENCIAS} />
      </div>
      <div className="flex flex-col gap-1.5">
        <span className="text-sm font-medium">Buscar em</span>
        <Segmentado<TipoObjeto> rotulo="Buscar em" valor={objeto} aoMudar={trocarObjeto}
          opcoes={botao ? OBJETOS.filter((o) => leParametros(o.valor)) : OBJETOS} />
        {botao && <span className="legenda">O botão chama uma proc ou função. View e tabela aparecem como lista, texto ou número.</span>}
      </div>
      <label className="campo">
        Nome da {nomeObjeto}
        <input value={nomeDigitado} spellCheck={false} autoComplete="off" placeholder="Digite o nome exato"
          className={nomeDigitado.trim() && !escolhido ? "border-destructive/60" : undefined}
          onChange={(e) => digitar(e.target.value)} />
      </label>
      {busca && (
        <p className={busca.ok ? "legenda flex items-start gap-1.5" : "flex items-start gap-1.5 text-xs text-destructive"} style={{ margin: 0 }}>
          {busca.ok ? <Check className="mt-0.5 size-3.5 shrink-0 text-emerald-600" /> : <X className="mt-0.5 size-3.5 shrink-0" />}
          <span>{busca.texto}</span>
        </p>
      )}
      {/* view e tabela não têm Entrada e saída: a coluna se escolhe aqui (proc e função: OUT "Este componente") */}
      {escolhido && !botao && !leParametros(objeto) && (
        <label className="campo">
          Qual coluna do objeto será retornada no formulário?
          <select value={fonte.coluna ?? ""} onChange={(e) => mudar({ coluna: e.target.value || null })}>
            <option value="">{padraoIdRotulo ? "Padrão: mostra rotulo, grava id" : "Escolha…"}</option>
            {colunas.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
        </label>
      )}
      {escolhido && !botao && !leParametros(objeto) && (
        <FiltrosRetorno filtros={fonte.filtros ?? []} colunas={colunas} componentes={componentes}
          nomeObjeto={nomeObjeto} aoMudar={(f) => mudar({ filtros: f })} />
      )}
      {escolhido && leParametros(objeto) && (
        <EntradaSaida parametros={escolhido.parametros} colunas={colunas} fonte={fonte}
          componentes={componentes} nomeObjeto={nomeObjeto} paraEste={!botao} aoMudar={mudar} />
      )}
    </section>
  );
}

type Filtro = NonNullable<FonteLista["filtros"]>[number];
const OPS_FILTRO: { op: Filtro["op"]; rotulo: string }[] = [
  { op: "=", rotulo: "=" },
  { op: "!=", rotulo: "≠" },
  { op: "contem", rotulo: "contém" },
];
const FIXO = "__fixo__";

/**
 * Filtro de retorno de view e tabela (opcional): só as linhas em que a coluna bate com o valor de
 * um componente ou com um valor fixo. Ex.: filial = Filial Origem traz as funcionárias da filial.
 */
function FiltrosRetorno({ filtros, colunas, componentes, nomeObjeto, aoMudar }: {
  filtros: Filtro[];
  colunas: string[];
  componentes: Campo[];
  nomeObjeto: string;
  aoMudar: (f: Filtro[]) => void;
}) {
  const trocar = (i: number, m: Partial<Filtro>) => aoMudar(filtros.map((f, j) => (j === i ? { ...f, ...m } : f)));
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium">Filtro de retorno <span className="legenda">(opcional)</span></span>
      {filtros.map((f, i) => {
        const origem = f.campo ?? FIXO;
        return (
          <div key={i} className="flex flex-col gap-1.5 rounded-lg border border-border bg-card p-2">
            <div className="grid grid-cols-[1fr_76px_1.3fr_28px] items-center gap-1.5">
              <select aria-label={`Coluna do filtro ${i + 1}`} value={f.coluna}
                onChange={(e) => trocar(i, { coluna: e.target.value })}>
                {colunas.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
              <select aria-label={`Condição do filtro ${i + 1}`} value={f.op ?? "="}
                onChange={(e) => trocar(i, { op: e.target.value as Filtro["op"] })}>
                {OPS_FILTRO.map((o) => <option key={o.op} value={o.op}>{o.rotulo}</option>)}
              </select>
              <select aria-label={`Valor do filtro ${i + 1}`} value={origem}
                className={origem !== FIXO && !f.campo ? "border-destructive/60" : undefined}
                onChange={(e) => trocar(i, e.target.value === FIXO
                  ? { campo: null, valor: f.valor ?? "" } : { campo: e.target.value, valor: null })}>
                {componentes.map((c) => <option key={c.id} value={c.id}>{c.rotulo}</option>)}
                <option value={FIXO}>Valor fixo…</option>
              </select>
              <button type="button" aria-label={`Remover filtro ${i + 1}`}
                onClick={() => aoMudar(filtros.filter((_, j) => j !== i))}
                className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive">
                <X className="size-3.5" />
              </button>
            </div>
            {origem === FIXO && (
              <input aria-label={`Valor fixo do filtro ${i + 1}`} placeholder="Valor" value={f.valor ?? ""}
                className={!(f.valor ?? "").trim() ? "border-destructive/60" : undefined}
                onChange={(e) => trocar(i, { valor: e.target.value })} />
            )}
          </div>
        );
      })}
      {filtros.length > 1 && <span className="legenda">Os filtros valem juntos (E).</span>}
      <button type="button" disabled={!colunas.length}
        onClick={() => aoMudar([...filtros, { coluna: colunas[0], op: "=", campo: componentes[0]?.id ?? null, valor: componentes.length ? null : "" }])}
        className="inline-flex h-9 w-fit items-center gap-1.5 rounded-lg border border-border bg-card px-3 text-[13px] font-medium transition-colors hover:bg-muted disabled:opacity-50">
        <Plus className="size-3.5" /> Adicionar filtro
      </button>
      {!filtros.length && <span className="legenda">Sem filtro, a {nomeObjeto} traz todas as linhas.</span>}
    </div>
  );
}

type Direcao = "IN" | "OUT";

/**
 * Proc e função: cada parâmetro e coluna, com o tipo (IN: o componente envia o valor; OUT: a
 * coluna devolvida preenche o componente). Vêm do catálogo; a TI pode trocar o tipo e adicionar
 * outros. IN fica em `parametros`, OUT em `preenche`; "" = ainda sem componente. O OUT
 * "Este componente" é a `coluna` (o que aparece e é gravado no próprio componente).
 */
const ESTE = "__este__";

function EntradaSaida({ parametros, colunas, fonte, componentes, nomeObjeto, paraEste, aoMudar }: {
  parametros: string[];
  colunas: string[];
  fonte: FonteLista;
  componentes: Campo[];
  nomeObjeto: string;
  /** O OUT pode ir para o próprio componente (não vale para o botão, que não guarda valor). */
  paraEste: boolean;
  aoMudar: (m: Partial<FonteLista>) => void;
}) {
  const [novo, setNovo] = useState("");
  const padrao = (nome: string): Direcao => (parametros.includes(nome) ? "IN" : "OUT");
  const doCatalogo = (nome: string) => parametros.includes(nome) || colunas.includes(nome);
  const nomes = [...new Set([...parametros, ...colunas, ...Object.keys(fonte.parametros), ...Object.keys(fonte.preenche)])];
  const linhas = nomes.map((nome) => {
    const direcao: Direcao = nome in fonte.parametros ? "IN" : nome in fonte.preenche ? "OUT" : padrao(nome);
    const este = paraEste && direcao === "OUT" && fonte.coluna === nome;
    return { nome, direcao, valor: este ? ESTE : (direcao === "IN" ? fonte.parametros[nome] : fonte.preenche[nome]) ?? "" };
  });
  const entradas = new Set(Object.values(fonte.parametros).filter(Boolean));

  /** Grava a linha: tipo e componente. Linha do catálogo no tipo de sempre e sem componente sai do registro. */
  const gravar = (nome: string, direcao: Direcao, campo: string) => {
    const { [nome]: _a, ...ins } = fonte.parametros;
    const { [nome]: _b, ...outs } = fonte.preenche;
    // "Este componente": a linha vira a coluna do próprio componente (só uma pode ser)
    if (direcao === "OUT" && campo === ESTE) return aoMudar({ parametros: ins, preenche: outs, coluna: nome });
    const coluna = fonte.coluna === nome ? null : fonte.coluna;
    const guardar = campo !== "" || !doCatalogo(nome) || direcao !== padrao(nome);
    if (direcao === "IN") {
      // o componente que vira entrada deixa de receber saída (apagaria o que a pessoa escolheu)
      const semEle = campo ? Object.fromEntries(Object.entries(outs).filter(([, d]) => d !== campo)) : outs;
      aoMudar({ parametros: guardar ? { ...ins, [nome]: campo } : ins, preenche: semEle, coluna });
    } else {
      aoMudar({ parametros: ins, preenche: guardar ? { ...outs, [nome]: campo } : outs, coluna });
    }
  };
  const remover = (nome: string) => {
    const { [nome]: _a, ...ins } = fonte.parametros;
    const { [nome]: _b, ...outs } = fonte.preenche;
    aoMudar({ parametros: ins, preenche: outs, coluna: fonte.coluna === nome ? null : fonte.coluna });
  };
  const nomeNovo = novo.trim();
  const adicionar = () => {
    if (!nomeNovo || nomes.includes(nomeNovo)) return;
    gravar(nomeNovo, "IN", "");
    setNovo("");
  };

  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-medium">Entrada e saída</span>
      <div className="overflow-hidden rounded-lg border border-border bg-card">
        <table className="w-full text-[13px]">
          <thead className="bg-muted/60 text-xs text-muted-foreground">
            <tr>
              <th scope="col" className="px-2 py-1.5 text-left font-medium">Parâmetro / coluna</th>
              <th scope="col" className="px-1 py-1.5 text-left font-medium">Tipo</th>
              <th scope="col" className="px-2 py-1.5 text-left font-medium">Componente</th>
              <th scope="col" className="w-7"><span className="sr-only">Remover</span></th>
            </tr>
          </thead>
          <tbody>
            {linhas.map((l) => (
              <tr key={l.nome} className="group border-t border-border transition-colors hover:bg-muted/40">
                <td className="max-w-[100px] px-2 py-1.5">
                  <code className="block truncate text-[11px] text-muted-foreground" title={l.nome}>{l.nome}</code>
                </td>
                <td className="px-1 py-1">
                  <select aria-label={`Tipo de ${l.nome}`} value={l.direcao}
                    onChange={(e) => gravar(l.nome, e.target.value as Direcao, l.valor)}
                    className={l.direcao === "IN"
                      ? "w-[68px] bg-indigo-50 text-[11px] font-semibold text-indigo-700"
                      : "w-[68px] bg-emerald-50 text-[11px] font-semibold text-emerald-700"}>
                    <option value="IN">IN</option>
                    <option value="OUT">OUT</option>
                  </select>
                </td>
                <td className="px-2 py-1">
                  <select aria-label={`${l.direcao === "IN" ? "Componente que envia" : "Componente que recebe"} ${l.nome}`}
                    className={l.direcao === "IN" && !l.valor ? "w-full border-destructive/60" : "w-full"}
                    value={l.valor} onChange={(e) => gravar(l.nome, l.direcao, e.target.value)}>
                    <option value="">{l.direcao === "IN" ? "— não ligado —" : "não usar"}</option>
                    {paraEste && l.direcao === "OUT" && <option value={ESTE}>Este componente</option>}
                    {componentes.filter((c) => l.direcao === "IN" || !entradas.has(c.id))
                      .map((c) => <option key={c.id} value={c.id}>{c.rotulo}</option>)}
                  </select>
                </td>
                <td className="pr-1 text-center">
                  {!doCatalogo(l.nome) && (
                    <button type="button" aria-label={`Remover ${l.nome}`} onClick={() => remover(l.nome)}
                      className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive">
                      <X className="size-3.5" />
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {!linhas.length && (
              <tr><td colSpan={4} className="px-2 py-2 text-xs text-muted-foreground">Esta {nomeObjeto} não tem parâmetros nem colunas.</td></tr>
            )}
          </tbody>
        </table>
      </div>
      <div className="flex items-center gap-2">
        <input aria-label="Nome do novo parâmetro" placeholder="@novo_parametro" value={novo}
          onChange={(e) => setNovo(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); adicionar(); } }} />
        <button type="button" disabled={!nomeNovo || nomes.includes(nomeNovo)} onClick={adicionar}
          className="inline-flex h-9 shrink-0 items-center gap-1.5 rounded-lg border border-border bg-card px-3 text-[13px] font-medium transition-colors hover:bg-muted disabled:opacity-50">
          <Plus className="size-3.5" /> Adicionar parâmetro
        </button>
      </div>
      <span className="legenda">IN: o valor do componente vai para a {nomeObjeto}. OUT: o que a {nomeObjeto} devolve preenche o componente.</span>
    </div>
  );
}

/** Troca o id de um campo em todo o processo (condições, procedures, regras, exportação). */
function renomearCampo(p: Processo, de: string, para: string): Processo {
  // só onde um campo é citado: o id do próprio campo, condições ("campo"), parâmetros e
  // preenchimentos de procedures, responsável por loja e a exportação. Nunca outras chaves
  // ou textos iguais (um campo "nome" não pode mexer no nome do processo).
  const c = structuredClone(p);
  const trocarValores = (m: Record<string, string> | undefined) => {
    if (m) for (const k of Object.keys(m)) if (m[k] === de) m[k] = para;
  };
  const trocarChave = (m: Record<string, unknown> | undefined) => {
    if (m && de in m) {
      m[para] = m[de];
      delete m[de];
    }
  };
  const visitar = (x: unknown): void => {
    if (Array.isArray(x)) return x.forEach(visitar);
    if (!x || typeof x !== "object") return;
    const o = x as Record<string, unknown>;
    for (const [k, v] of Object.entries(o)) {
      if ((k === "campo" || k === "campoLoja") && v === de) o[k] = para;
      else if ((k === "parametros" || k === "preenche") && v && typeof v === "object" && !Array.isArray(v))
        trocarValores(v as Record<string, string>);
      else visitar(v);
    }
  };
  for (const passo of c.formulario.passos)
    for (const secao of passo.secoes)
      for (const campo of secao.campos) {
        if (campo.id === de) campo.id = para;
        visitar(campo.mostrarQuando);
        visitar(campo.lista);
        campo.colunas.forEach((col) => { visitar(col.mostrarQuando); visitar(col.lista); });
      }
  c.etapas.forEach(visitar);
  c.raias.forEach((r) => visitar(r.responsavel));
  trocarChave(c.exportacao.formulario.colunas);
  trocarChave(c.exportacao.transacao.colunas);
  trocarChave(c.exportacao.itens);
  return c;
}

// ---------------- condições para o componente aparecer ----------------

type Simples = { campo: string; op: string; valor?: unknown };
const OPERACOES = [
  { op: "=", rotulo: "=" },
  { op: "!=", rotulo: "≠" },
  { op: "preenchido", rotulo: "preenchido" },
  { op: "vazio", rotulo: "não preenchido" },
];
const SEM_VALOR = new Set(["preenchido", "vazio"]);

/** Lê a condição gravada como uma lista simples ligada por E ou OU (null = formato que a tela não monta). */
function lerCondicoes(c: Condicao | null): { ligacao: "e" | "ou"; itens: Simples[] } | null {
  if (!c) return { ligacao: "e", itens: [] };
  if ("campo" in c) return { ligacao: "e", itens: [c] };
  const ligacao = "e" in c ? "e" : "ou" in c ? "ou" : null;
  if (!ligacao) return null;
  const lista = "e" in c ? c.e : "ou" in c ? c.ou : [];
  return lista.every((x) => "campo" in x) ? { ligacao, itens: lista as Simples[] } : null;
}

function montarCondicao(ligacao: "e" | "ou", itens: Simples[]): Condicao | null {
  if (itens.length === 0) return null;
  if (itens.length === 1) return itens[0];
  return ligacao === "e" ? { e: itens } : { ou: itens };
}

function EditorCondicoes({ valor, outros, aoMudar }: {
  valor: Condicao | null;
  outros: Campo[];
  aoMudar: (c: Condicao | null) => void;
}) {
  const lida = lerCondicoes(valor);
  if (!lida) {
    return (
      <fieldset className="grupo-campos">
        <legend>Mostrar só quando</legend>
        <p className="legenda">Condição composta, montada fora desta tela. Mantida como está.</p>
      </fieldset>
    );
  }
  const { ligacao, itens } = lida;
  const nova = (): Simples => ({ campo: outros[0]?.id ?? "", op: "=", valor: "" });
  const salvar = (l: "e" | "ou", lista: Simples[]) => aoMudar(montarCondicao(l, lista));
  const mudarItem = (i: number, m: Partial<Simples>) => salvar(ligacao, itens.map((x, j) => (j === i ? { ...x, ...m } : x)));

  return (
    <fieldset className="grupo-campos">
      <legend>Mostrar só quando</legend>
      <label className="opcao">
        <input type="checkbox" checked={itens.length > 0} onChange={(e) => salvar(ligacao, e.target.checked ? [nova()] : [])} />
        Este componente depende de outra resposta
      </label>
      {itens.map((cond, i) => {
        const campoCond = outros.find((c) => c.id === cond.campo);
        return (
          <div key={i} className="flex flex-col gap-2">
            {i > 0 && (
              <div className="flex items-center gap-2">
                <span className="h-px flex-1 bg-border" />
                <Segmentado<"e" | "ou"> rotulo="Como juntar as condições" valor={ligacao} aoMudar={(l) => salvar(l, itens)}
                  opcoes={[{ valor: "e", rotulo: "E" }, { valor: "ou", rotulo: "OU" }]} />
                <span className="h-px flex-1 bg-border" />
              </div>
            )}
            <div className="linha-condicao flex items-center gap-1.5">
              <select aria-label={`Campo da condição ${i + 1}`} className="min-w-0 flex-1" value={cond.campo}
                onChange={(e) => mudarItem(i, { campo: e.target.value, valor: "" })}>
                {outros.map((c) => <option key={c.id} value={c.id}>{c.rotulo}</option>)}
              </select>
              <select aria-label={`Operação da condição ${i + 1}`} className="w-auto shrink-0" value={cond.op}
                onChange={(e) => mudarItem(i, SEM_VALOR.has(e.target.value) ? { op: e.target.value, valor: undefined } : { op: e.target.value })}>
                {OPERACOES.map((o) => <option key={o.op} value={o.op}>{o.rotulo}</option>)}
              </select>
              {!SEM_VALOR.has(cond.op) && (campoCond?.opcoes.length ? (
                <select aria-label={`Valor da condição ${i + 1}`} className="min-w-0 flex-1" value={String(cond.valor ?? "")}
                  onChange={(e) => mudarItem(i, { valor: e.target.value })}>
                  <option value="">—</option>
                  {campoCond.opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
                </select>
              ) : (
                <input aria-label={`Valor da condição ${i + 1}`} className="min-w-0 flex-1" value={String(cond.valor ?? "")}
                  onChange={(e) => mudarItem(i, { valor: e.target.value })} />
              ))}
              <button type="button" aria-label={`Remover condição ${i + 1}`} title="Remover condição"
                onClick={() => salvar(ligacao, itens.filter((_, j) => j !== i))}
                className="flex size-8 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive">
                <X className="size-4" />
              </button>
            </div>
          </div>
        );
      })}
      {itens.length > 0 && (
        <button type="button" onClick={() => salvar(ligacao, [...itens, nova()])}
          className="inline-flex h-8 items-center gap-1.5 self-start rounded-md border border-dashed border-border bg-card px-2.5 text-xs font-medium text-muted-foreground transition-all hover:border-primary/50 hover:bg-primary/5 hover:text-primary">
          <Plus className="size-3.5" /> Adicionar condição
        </button>
      )}
    </fieldset>
  );
}

// ---------------- valor que depende de outra resposta ----------------

const TIPOS_COM_VALOR = new Set<TipoCampo>(["texto", "texto_longo", "numero", "data", "escolha_unica"]);
type Regra = { se: Condicao; valor: unknown };

/** Ex.: Cor = verde → 120 reais; Cor = azul → 100 reais. Vale a primeira regra que bater. */
function EditorValores({ campo, outros, aoMudar }: {
  campo: Campo;
  outros: Campo[];
  aoMudar: (v: Regra[]) => void;
}) {
  const regras = campo.valoresPorCondicao ?? [];
  const nova = (): Regra => ({ se: { campo: outros[0]?.id ?? "", op: "=", valor: "" }, valor: "" });
  const mudar = (i: number, r: Regra) => aoMudar(regras.map((x, j) => (j === i ? r : x)));

  return (
    <fieldset className="grupo-campos">
      <legend>Valor automático</legend>
      <label className="opcao">
        <input type="checkbox" checked={regras.length > 0} onChange={(e) => aoMudar(e.target.checked ? [nova()] : [])} />
        O valor depende de outra resposta
      </label>
      {regras.map((regra, i) => {
        if (!("campo" in regra.se)) {
          return <p key={i} className="legenda">Regra {i + 1}: condição composta, montada fora desta tela. Mantida como está.</p>;
        }
        const cond = regra.se;
        const campoCond = outros.find((c) => c.id === cond.campo);
        return (
          <div key={i} className="flex flex-col gap-1.5 rounded-lg border border-border bg-muted/40 p-2">
            <div className="flex items-center gap-1.5">
              <span className="w-6 shrink-0 text-xs font-medium text-muted-foreground">Se</span>
              <select aria-label={`Campo da regra ${i + 1}`} className="min-w-0 flex-1" value={cond.campo}
                onChange={(e) => mudar(i, { ...regra, se: { campo: e.target.value, op: cond.op, valor: SEM_VALOR.has(cond.op) ? undefined : "" } })}>
                {outros.map((c) => <option key={c.id} value={c.id}>{c.rotulo}</option>)}
              </select>
              <select aria-label={`Operação da regra ${i + 1}`} className="w-auto shrink-0" value={cond.op}
                onChange={(e) => mudar(i, { ...regra, se: SEM_VALOR.has(e.target.value) ? { campo: cond.campo, op: e.target.value } : { ...cond, op: e.target.value } })}>
                {OPERACOES.map((o) => <option key={o.op} value={o.op}>{o.rotulo}</option>)}
              </select>
              {!SEM_VALOR.has(cond.op) && (campoCond?.opcoes.length ? (
                <select aria-label={`Valor da regra ${i + 1}`} className="min-w-0 flex-1" value={String(cond.valor ?? "")}
                  onChange={(e) => mudar(i, { ...regra, se: { ...cond, valor: e.target.value } })}>
                  <option value="">—</option>
                  {campoCond.opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
                </select>
              ) : (
                <input aria-label={`Valor da regra ${i + 1}`} className="min-w-0 flex-1" value={String(cond.valor ?? "")}
                  onChange={(e) => mudar(i, { ...regra, se: { ...cond, valor: e.target.value } })} />
              ))}
              <button type="button" aria-label={`Remover regra ${i + 1}`} title="Remover regra"
                onClick={() => aoMudar(regras.filter((_, j) => j !== i))}
                className="flex size-8 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive">
                <X className="size-4" />
              </button>
            </div>
            <div className="flex items-center gap-1.5">
              <span className="w-6 shrink-0 text-xs font-medium text-muted-foreground">=</span>
              {campo.tipo === "escolha_unica" ? (
                <select aria-label={`Valor do componente na regra ${i + 1}`} className="min-w-0 flex-1" value={String(regra.valor ?? "")}
                  onChange={(e) => mudar(i, { ...regra, valor: e.target.value })}>
                  <option value="">—</option>
                  {campo.opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
                </select>
              ) : (
                <input aria-label={`Valor do componente na regra ${i + 1}`} className="min-w-0 flex-1"
                  type={campo.tipo === "numero" ? "number" : campo.tipo === "data" ? "date" : "text"}
                  value={String(regra.valor ?? "")}
                  onChange={(e) => mudar(i, { ...regra, valor: campo.tipo === "numero" && e.target.value !== "" ? Number(e.target.value) : e.target.value })} />
              )}
              <span className="w-8 shrink-0" />
            </div>
          </div>
        );
      })}
      {regras.length > 0 && (
        <>
          <button type="button" onClick={() => aoMudar([...regras, nova()])}
            className="inline-flex h-8 items-center gap-1.5 self-start rounded-md border border-dashed border-border bg-card px-2.5 text-xs font-medium text-muted-foreground transition-all hover:border-primary/50 hover:bg-primary/5 hover:text-primary">
            <Plus className="size-3.5" /> Adicionar regra
          </button>
          <p className="legenda">Vale a primeira regra que bater; se nenhuma bater, o componente fica vazio.
            {campo.tipo === "escolha_unica" && " Com uma regra atendida, só a opção dela aparece."}
            {!campo.somenteLeitura && " Marque “Somente leitura” para a pessoa não trocar o valor."}</p>
        </>
      )}
    </fieldset>
  );
}

const PERSONALIZADO = "__personalizado__";

/** Formato do texto curto ou do número: livre, um dos prontos (CPF, celular…) ou um personalizado.
    No número, só formatos de números (0). */
function FormatoTexto({ campo, aoMudar }: { campo: Campo; aoMudar: (m: Partial<Campo>) => void }) {
  const ehNumero = campo.tipo === "numero";
  const formatos = ehNumero ? FORMATOS.filter((f) => soNumeros(f.mascara)) : FORMATOS;
  const mascara = campo.mascara ?? null;
  const pronto = formatos.find((f) => f.mascara === mascara);
  const [personalizado, setPersonalizado] = useState(mascara !== null && !pronto);
  const valor = mascara === null && !personalizado ? "" : pronto && !personalizado ? pronto.mascara : PERSONALIZADO;
  return (
    <div className="flex flex-col gap-1.5">
      <label className="campo">
        Formato
        <select value={valor} onChange={(e) => {
          const v = e.target.value;
          setPersonalizado(v === PERSONALIZADO);
          aoMudar({ mascara: v === "" ? null : v === PERSONALIZADO ? (mascara ?? "") : v });
        }}>
          <option value="">Livre (sem formato)</option>
          {formatos.map((f) => <option key={f.mascara} value={f.mascara}>{f.rotulo} · {f.mascara}</option>)}
          <option value={PERSONALIZADO}>Personalizado</option>
        </select>
      </label>
      {valor === PERSONALIZADO && (
        <label className="campo">
          Formato personalizado
          <input value={mascara ?? ""} placeholder="Ex.: 000-000-000-00" className="font-mono"
            onChange={(e) => aoMudar({ mascara: ehNumero ? e.target.value.replace(/[A*]/gi, "") : e.target.value })} />
        </label>
      )}
      {mascara && <span className="legenda">A pessoa digita só {ehNumero ? "os números" : "os números e letras"}; a pontuação aparece sozinha.</span>}
    </div>
  );
}

// ---------------- data: de quando até quando a pessoa pode escolher ----------------

function LimitesData({ campo, aoMudar }: { campo: Campo; aoMudar: (m: Partial<Campo>) => void }) {
  const numero = (v: string) => (v.trim() === "" || Number.isNaN(Number(v)) ? null : Math.round(Number(v)));
  return (
    <div className="flex flex-col gap-1.5">
      <div className="linha-dupla">
        <label className="campo">
          A partir de <span className="legenda">(dias de hoje)</span>
          <input type="number" defaultValue={campo.dataMin ?? ""} placeholder="Sem limite"
            onBlur={(e) => aoMudar({ dataMin: numero(e.target.value) })} />
        </label>
        <label className="campo">
          Até <span className="legenda">(dias de hoje)</span>
          <input type="number" defaultValue={campo.dataMax ?? ""} placeholder="Sem limite"
            onBlur={(e) => aoMudar({ dataMax: numero(e.target.value) })} />
        </label>
      </div>
      <span className="legenda">0 = hoje, 1 = amanhã, 30 = daqui a 30 dias, −1 = ontem.</span>
    </div>
  );
}
