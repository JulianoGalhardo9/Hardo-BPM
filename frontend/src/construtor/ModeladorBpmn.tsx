/*
 * Modelador de processos em BPMN 2.0 (bpmn-js), no estilo dos modeladores BPMN clássicos:
 * paleta de formas com nomes à esquerda, raias (funções) no centro (os atalhos aparecem ao lado
 * do elemento) e propriedades à direita. O desenho vira as etapas e setas que o motor executa.
 * A Pool existe só por baixo, para segurar as raias: não aparece na paleta e não pode ser apagada.
 */
import BpmnModeler from "bpmn-js/lib/Modeler";
import type { Foco } from "../pages/ConstrutorEditor";
import "bpmn-js/dist/assets/diagram-js.css";
import "bpmn-js/dist/assets/bpmn-js.css";
import "bpmn-js/dist/assets/bpmn-font/css/bpmn-embedded.css";
import {
  ArrowRight,
  CheckCircle2,
  Circle,
  CircleDot,
  Cog,
  Diamond,
  ExternalLink,
  Hand,
  Plus,
  X,
  Maximize2,
  SquareUser,
  Undo2,
  Redo2,
  ZoomIn,
  ZoomOut,
  Pencil,
  Users,
  type LucideIcon,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";
import type { AcessoCampo, Campo, Funcao, ProcedureCatalogo, Processo, Responsavel, TipoEtapa, UsuarioAdmin } from "@/api";
import { DialogoFuncao } from "@/components/DialogoFuncao";
import { Avatar, Input, Label } from "@/components/ui/basicos";
import { Segmentado } from "@/components/ui/escolhas";
import { Dica, Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/sobreposicoes";
import { cn } from "@/lib/utils";
import {
  converter, ehHumano, ehNo, idEtapa, papelDaSeta, raiaDoElemento, ROTULO_REPROVAR, ROTULO_VENCER, type Elemento,
} from "./bpmnParaDefinicao";
import { LigacaoParametros } from "./LigacaoParametros";
import { ligarParametros, todosCampos } from "./util";

// ---------------- paleta ----------------

type ItemPaleta = { id: string; rotulo: string; icone: LucideIcon; tipo?: string; etapa?: TipoEtapa; acao?: "raia" | "seta" | "mao" };
const GRUPOS: { titulo: string; itens: ItemPaleta[] }[] = [
  {
    titulo: "Quem faz",
    itens: [{ id: "raia", rotulo: "Função", icone: Users, acao: "raia" }],
  },
  {
    titulo: "Eventos",
    itens: [
      { id: "inicio", rotulo: "Início", icone: Circle, tipo: "bpmn:StartEvent" },
      { id: "fim", rotulo: "Fim", icone: CircleDot, tipo: "bpmn:EndEvent" },
    ],
  },
  {
    titulo: "Atividades",
    itens: [
      { id: "tarefa", rotulo: "Tarefa", icone: SquareUser, tipo: "bpmn:UserTask", etapa: "tarefa" },
      { id: "aprovacao", rotulo: "Aprovação", icone: CheckCircle2, tipo: "bpmn:UserTask", etapa: "aprovacao" },
      { id: "automacao", rotulo: "Automação", icone: Cog, tipo: "bpmn:ServiceTask", etapa: "automacao" },
      { id: "subprocesso", rotulo: "Iniciar processo", icone: ExternalLink, tipo: "bpmn:CallActivity", etapa: "subprocesso" },
    ],
  },
  {
    titulo: "Decisões",
    itens: [{ id: "decisao", rotulo: "Decisão (Sim/Não)", icone: Diamond, tipo: "bpmn:ExclusiveGateway" }],
  },
  {
    titulo: "Conexões",
    itens: [
      { id: "seta", rotulo: "Seta", icone: ArrowRight, acao: "seta" },
      { id: "mao", rotulo: "Mover o quadro", icone: Hand, acao: "mao" },
    ],
  },
];

const OPERADORES = [
  { op: "=", rotulo: "é igual a" },
  { op: "!=", rotulo: "é diferente de" },
  { op: ">", rotulo: "é maior que" },
  { op: "<", rotulo: "é menor que" },
  { op: "preenchido", rotulo: "está preenchido" },
  { op: "vazio", rotulo: "está vazio" },
];

/** Os acessos que as pessoas têm hoje, mostrados ao lado de cada membro da função. */
const ACESSO: Record<string, string> = { usuario: "Usuário comum", gerente: "Usuário comum", admin: "Admin" };
/** Na ferramentinha (trocar o tipo) só aparecem estes. */
const TROCAS_PERMITIDAS = new Set(["replace-with-task", "replace-with-service-task", "replace-with-send-task", "replace-with-receive-task"]);

/** Ponto no meio do caminho da seta (metade do comprimento, seguindo as dobras). */
function meioDaSeta(pontos: { x: number; y: number }[]) {
  const trechos = pontos.slice(1).map((b, i) => Math.hypot(b.x - pontos[i].x, b.y - pontos[i].y));
  let falta = trechos.reduce((a, b) => a + b, 0) / 2;
  for (let i = 0; i < trechos.length; i++) {
    if (falta <= trechos[i] && trechos[i] > 0) {
      const t = falta / trechos[i];
      return { x: pontos[i].x + (pontos[i + 1].x - pontos[i].x) * t, y: pontos[i].y + (pontos[i + 1].y - pontos[i].y) * t };
    }
    falta -= trechos[i];
  }
  return pontos[pontos.length - 1];
}

/** Campo que diz a loja do pedido: uma lista de filial/loja, de preferência. */
function campoDaLoja(processo: Processo): string | null {
  const listas = todosCampos(processo).filter((c) => c.tipo === "lista" && (c.lista?.exibicao ?? "lista") === "lista");
  const c = listas.find((x) => /filial|loja/i.test(`${x.id} ${x.rotulo}`)) ?? listas[0];
  return c?.id ?? null;
}

/** Troca o responsável de uma raia (e cria a raia na definição, se ainda não estiver lá). */
function comResponsavel(processo: Processo, raiaId: string, nome: string, resp: Responsavel) {
  const atuais = processo.raias;
  return atuais.some((r) => r.id === raiaId)
    ? atuais.map((r) => (r.id === raiaId ? { ...r, nome, responsavel: resp } : r))
    : [...atuais, { id: raiaId, nome, responsavel: resp }];
}

interface Props {
  processo: Processo;
  catalogo: ProcedureCatalogo[];
  usuarios: UsuarioAdmin[];
  funcoes: Funcao[];
  aoMudarFuncoes: () => void;
  idsComProblema: Set<string>;
  /** Levar até uma etapa ou função apontada por um aviso. */
  foco?: Foco;
  aoMudar: (p: Processo) => void;
}

export default function ModeladorBpmn({ processo, catalogo, usuarios, funcoes, aoMudarFuncoes, idsComProblema, foco, aoMudar }: Props) {
  const [dialogoFuncao, setDialogoFuncao] = useState<{ funcao: Funcao | null; raia: string | null } | null>(null);
  const quadro = useRef<HTMLDivElement>(null);
  const modeler = useRef<BpmnModeler | null>(null);
  const processoRef = useRef(processo);
  processoRef.current = processo;
  const tiposNovos = useRef<Record<string, TipoEtapa>>({});
  const [selecionado, setSelecionado] = useState<Elemento | null>(null);
  const [versaoSel, setVersaoSel] = useState(0); // força redesenho do painel quando o elemento muda

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const servico = <T = any,>(nome: string): T => modeler.current!.get(nome) as T;

  /** Lê o desenho e atualiza etapas, setas, raias e o XML do processo. */
  const sincronizar = useCallback(async (mudanca?: Partial<Processo>) => {
    const m = modeler.current;
    if (!m) return;
    const base = { ...processoRef.current, ...mudanca };
    const elementos = servico<{ getAll: () => Elemento[] }>("elementRegistry").getAll();
    const { xml } = await m.saveXML({ format: false });
    const novo: Processo = { ...base, ...converter(elementos, base, tiposNovos.current), bpmn: xml ?? base.bpmn };
    processoRef.current = novo;
    aoMudar(novo);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aoMudar]);

  // ---------- cria o modelador uma vez por processo ----------
  useEffect(() => {
    // a rodinha do mouse só dá zoom (não rola o desenho nem a página)
    const m = new BpmnModeler({ container: quadro.current!, zoomScroll: { enabled: false } });
    modeler.current = m;
    let vivo = true;
    let espera: number | undefined;

    m.importXML(processoRef.current.bpmn ?? "").then(() => {
      if (!vivo) return;
      servico("canvas").zoom("fit-viewport", "auto");
    }).catch(() => undefined);

    // ---- ajustes do bpmn-js para o nosso construtor ----
    const contextPad = servico("contextPad");
    // ferramentinha só em atividades; a Pool não tem lixeira
    contextPad.registerProvider(500, {
      getContextPadEntries: (el: Elemento) => (entradas: Record<string, unknown>) => {
        if (!el.businessObject?.$instanceOf?.("bpmn:Task")) delete entradas.replace;
        if (el.type === "bpmn:Participant") delete entradas.delete;
        return entradas;
      },
    });
    // trocar o tipo: só task, service task, send task e receive task
    servico("popupMenu").registerProvider("bpmn-replace", 500, {
      getPopupMenuEntries: () => (entradas: Record<string, unknown>) =>
        Object.fromEntries(Object.entries(entradas).filter(([k]) => TROCAS_PERMITIDAS.has(k))),
      getPopupMenuHeaderEntries: () => () => ({}),
    });
    // atalhos da seta (lixeira) no meio dela, e não no fim
    const posicaoOriginal = contextPad._getPosition.bind(contextPad);
    contextPad._getPosition = (alvo: Elemento) => {
      if (Array.isArray(alvo) || !alvo.waypoints) return posicaoOriginal(alvo);
      const vb = servico("canvas").viewbox();
      const meio = meioDaSeta(alvo.waypoints);
      return { left: (meio.x - vb.x) * vb.scale + 10, top: (meio.y - vb.y) * vb.scale - 12 };
    };
    // o nome da raia é o da função: não se digita (nem o da Pool)
    const edicao = servico("directEditing");
    const ativarEdicao = edicao.activate.bind(edicao);
    edicao.activate = (el: Elemento) => (el.type === "bpmn:Lane" || el.type === "bpmn:Participant" ? false : ativarEdicao(el));
    // a Pool não pode ser apagada (nem pelo teclado)
    m.on("commandStack.elements.delete.preExecute", 2000, (e: { context: { elements: Elemento[] } }) => {
      e.context.elements = e.context.elements.filter((x) => x.type !== "bpmn:Participant");
    });

    // ao esticar ou encolher uma raia, o que está em cada raia anda junto com ela
    // (sem isso as atividades ficam paradas e caem na raia vizinha, mudando de função)
    type Foto = { raia: Elemento; y: number; dentro: Elemento[] };
    let fotos: Foto[] | null = null;
    m.on("commandStack.lane.resize.preExecute", (e: { context: { shape: Elemento } }) => {
      let pool = e.context.shape;
      while (pool.parent && pool.type !== "bpmn:Participant") pool = pool.parent;
      const registro = servico("elementRegistry");
      const formas: Elemento[] = registro.filter((x: Elemento) => !x.waypoints && !x.labelTarget && ehNo(x));
      fotos = registro
        .filter((x: Elemento) => x.type === "bpmn:Lane" && dentroDe(x, pool))
        .map((raia: Elemento) => {
          const refs = new Set(raia.businessObject.flowNodeRef ?? []);
          return { raia, y: raia.y, dentro: formas.filter((f) => refs.has(f.businessObject)) };
        });
    });
    m.on("commandStack.lane.resize.postExecuted", () => {
      const antes = fotos;
      fotos = null;
      if (!antes) return;
      const modelagem = servico("modeling");
      for (const { raia, y, dentro } of antes) {
        const dy = raia.y - y;
        if (dy && dentro.length) modelagem.moveElements(dentro, { x: 0, y: dy });
      }
    });

    const rodinha = (e: WheelEvent) => {
      if ((e.target as HTMLElement).closest(".djs-scrollable")) return; // menus do bpmn-js rolam normalmente
      e.preventDefault();
      const caixa = areaQuadro.getBoundingClientRect();
      const fator = -(e.deltaMode === 0 ? 0.02 : 0.32);
      const delta = Math.hypot(e.deltaX, e.deltaY) * Math.sign(e.deltaY) * fator;
      servico("zoomScroll").zoom(delta, { x: e.clientX - caixa.left, y: e.clientY - caixa.top });
    };
    const areaQuadro = quadro.current!;
    areaQuadro.addEventListener("wheel", rodinha, { passive: false });
    // o menu da ferramentinha fica fixo na tela: fecha quando a página rola, para não ficar solto
    const fecharMenu = (e: Event) => {
      if ((e.target as HTMLElement | null)?.closest?.(".djs-popup")) return;
      const menu = servico("popupMenu");
      if (menu.isOpen()) menu.close();
    };
    window.addEventListener("scroll", fecharMenu, true);

    m.on("commandStack.changed", () => {
      window.clearTimeout(espera);
      espera = window.setTimeout(() => void sincronizar(), 250);
    });
    m.on("selection.changed", (e: { newSelection: Elemento[] }) => {
      setSelecionado(e.newSelection[0] ?? null);
      setVersaoSel((v) => v + 1);
    });
    m.on("element.changed", (e: { element: Elemento }) => {
      setSelecionado((s: Elemento | null) => (s && s.id === e.element.id ? e.element : s));
      setVersaoSel((v) => v + 1);
    });
    return () => {
      vivo = false;
      window.clearTimeout(espera);
      window.removeEventListener("scroll", fecharMenu, true);
      areaQuadro.removeEventListener("wheel", rodinha);
      m.destroy();
      modeler.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [processo.codigo]);

  // ---------- destaca no desenho o que a verificação apontou ----------
  useEffect(() => {
    const m = modeler.current;
    if (!m) return;
    const canvas = servico("canvas");
    for (const el of servico<{ getAll: () => Elemento[] }>("elementRegistry").getAll()) {
      if (!ehNo(el)) continue;
      if (idsComProblema.has(idEtapa(el.id))) canvas.addMarker(el.id, "com-problema");
      else canvas.removeMarker(el.id, "com-problema");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [idsComProblema, processo.bpmn]);

  // ---------- um aviso apontou uma etapa ou função: seleciona e mostra no desenho ----------
  useEffect(() => {
    if (!foco?.n || !foco.item) return;
    const id = window.setTimeout(() => {
      const m = modeler.current;
      if (!m) return;
      const alvo = servico<{ getAll: () => Elemento[] }>("elementRegistry").getAll()
        .find((el) => el.id === foco.item || (ehNo(el) && idEtapa(el.id) === foco.item));
      if (!alvo) return;
      servico("selection").select(alvo);
      try {
        servico("canvas").scrollToElement(alvo, { top: 120, bottom: 120, left: 160, right: 160 });
      } catch {
        /* elemento fora do quadro visível: fica só selecionado */
      }
    }, 300); // espera o desenho carregar quando a aba acabou de abrir
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [foco?.n]);

  // ---------- paleta ----------
  const usarItem = (item: ItemPaleta, evento: ReactMouseEvent) => {
    const m = modeler.current;
    if (!m) return;
    const ev = evento.nativeEvent;
    if (item.acao === "seta") return servico("globalConnect").start(ev);
    if (item.acao === "mao") return servico("handTool").activateHand(ev);
    if (item.acao === "raia") {
      const pool = servico<{ getAll: () => Elemento[] }>("elementRegistry").getAll().find((e) => e.type === "bpmn:Participant");
      if (pool) servico("selection").select(servico("modeling").addLane(pool, "bottom"));
      return;
    }
    const forma = servico("elementFactory").createShape({ type: item.tipo });
    if (item.etapa) {
      tiposNovos.current[forma.id] = item.etapa;
      forma.businessObject.name = item.rotulo;
    }
    servico("create").start(ev, forma);
  };

  /** A raia passa a ser a função: ganha o nome dela e as atividades vão para os membros. */
  const aplicarFuncao = (raiaId: string, f: Funcao) => {
    const lane = servico("elementRegistry").get(raiaId);
    if (!lane) return;
    if ((lane.businessObject.name ?? "") !== f.nome) servico("modeling").updateLabel(lane, f.nome);
    const p = processoRef.current;
    // função com subfunção: a tarefa vai só para quem tem a loja do pedido (campo sugerido)
    const anterior = p.raias.find((r) => r.id === raiaId)?.responsavel?.campoLoja;
    const campoLoja = f.tem_subfuncao ? (anterior ?? campoDaLoja(p)) : null;
    const resp: Responsavel = { descricao: f.nome, tipo: "funcao", funcao: f.id, campoLoja };
    void sincronizar({ raias: comResponsavel(p, raiaId, f.nome, resp) });
  };

  const acaoQuadro = (acao: "mais" | "menos" | "ajustar" | "desfazer" | "refazer") => {
    const canvas = servico("canvas");
    if (acao === "ajustar") canvas.zoom("fit-viewport", "auto");
    else if (acao === "mais") canvas.zoom(canvas.zoom() * 1.2);
    else if (acao === "menos") canvas.zoom(canvas.zoom() / 1.2);
    else if (acao === "desfazer") servico("commandStack").undo();
    else servico("commandStack").redo();
  };

  return (
    <div className="grid h-[680px] grid-cols-[196px_minmax(0,1fr)_320px] overflow-hidden rounded-xl border border-border bg-card shadow-xs max-lg:grid-cols-1 max-lg:h-auto">
      {/* ---------- paleta ---------- */}
      <aside className="flex flex-col gap-3 overflow-y-auto border-r border-border bg-muted/40 p-3 max-lg:border-r-0 max-lg:border-b" aria-label="Formas">
        <span className="px-1 text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">Formas</span>
        {GRUPOS.map((g) => (
          <div key={g.titulo} className="flex flex-col gap-0.5">
            <span className="px-1 pb-1 text-[11px] font-medium text-muted-foreground">{g.titulo}</span>
            {g.itens.map((item) => (
              <button
                key={item.id}
                type="button"
                onMouseDown={(e) => !item.acao ? usarItem(item, e) : undefined}
                onClick={(e) => item.acao ? usarItem(item, e) : undefined}
                className="group flex items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-[13px] text-foreground/80 transition-all hover:bg-card hover:text-foreground hover:shadow-sm active:scale-[0.98]"
              >
                <span className="flex size-7 items-center justify-center rounded-md border border-border bg-card text-muted-foreground transition-colors group-hover:border-primary/40 group-hover:text-primary">
                  <item.icone className="size-4" strokeWidth={1.75} />
                </span>
                {item.rotulo}
              </button>
            ))}
          </div>
        ))}
        <p className="mt-auto px-1 text-[11px] leading-relaxed text-muted-foreground">
          Arraste uma forma para o quadro. Ao clicar num elemento, os atalhos ao lado criam o próximo passo.
        </p>
      </aside>

      {/* ---------- quadro ---------- */}
      <div className="relative min-h-[520px] bg-[radial-gradient(circle,#e4e4e7_1px,transparent_1px)] [background-size:18px_18px]">
        <div ref={quadro} className="modelador-bpmn absolute inset-0" />
        <div className="absolute bottom-3 left-3 flex gap-1 rounded-lg border border-border bg-card p-1 shadow-sm">
          {([
            ["desfazer", Undo2, "Desfazer (Ctrl+Z)"], ["refazer", Redo2, "Refazer (Ctrl+Y)"],
            ["menos", ZoomOut, "Diminuir"], ["mais", ZoomIn, "Aumentar"], ["ajustar", Maximize2, "Ajustar à tela"],
          ] as const).map(([acao, Icone, dica]) => (
            <Dica key={acao} texto={dica} lado="top">
              <button type="button" onClick={() => acaoQuadro(acao)} aria-label={dica}
                className="flex size-8 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground">
                <Icone className="size-4" />
              </button>
            </Dica>
          ))}
        </div>
      </div>

      {/* ---------- propriedades ---------- */}
      <aside className="flex flex-col overflow-y-auto border-l border-border max-lg:border-l-0 max-lg:border-t" aria-label="Propriedades">
        <div className="border-b border-border px-4 py-3">
          <span className="text-[11px] font-semibold tracking-wider text-muted-foreground uppercase">Propriedades</span>
        </div>
        <div className="p-4">
          {selecionado && modeler.current ? (
            <PainelPropriedades
              key={`${selecionado.id}-${versaoSel}`}
              elemento={selecionado}
              processo={processo}
              catalogo={catalogo}
              usuarios={usuarios}
              funcoes={funcoes}
              servico={servico}
              tiposNovos={tiposNovos.current}
              sincronizar={sincronizar}
              aoEscolherFuncao={aplicarFuncao}
              aoAbrirFuncao={(funcao, raia) => setDialogoFuncao({ funcao, raia })}
            />
          ) : (
            <p className="text-sm text-muted-foreground">Clique num elemento do desenho para ver e editar as propriedades.</p>
          )}
        </div>
      </aside>

      <DialogoFuncao
        aberto={dialogoFuncao !== null}
        funcao={dialogoFuncao?.funcao}
        usuarios={usuarios}
        aoFechar={() => setDialogoFuncao(null)}
        aoSalvar={(f) => {
          if (dialogoFuncao?.raia) aplicarFuncao(dialogoFuncao.raia, f);
          setDialogoFuncao(null);
          aoMudarFuncoes();
        }}
      />
    </div>
  );
}

// ---------------- painel de propriedades ----------------

function Campo_({ rotulo, children }: { rotulo: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label className="text-xs text-muted-foreground">{rotulo}</Label>
      {children}
    </div>
  );
}

function PainelPropriedades({ elemento, processo, catalogo, usuarios, funcoes, servico, tiposNovos, sincronizar, aoEscolherFuncao, aoAbrirFuncao }: {
  elemento: Elemento;
  processo: Processo;
  catalogo: ProcedureCatalogo[];
  usuarios: UsuarioAdmin[];
  funcoes: Funcao[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  servico: (nome: string) => any;
  tiposNovos: Record<string, TipoEtapa>;
  sincronizar: (m?: Partial<Processo>) => Promise<void>;
  aoEscolherFuncao: (raia: string, f: Funcao) => void;
  aoAbrirFuncao: (f: Funcao | null, raia: string | null) => void;
}) {
  const bo = elemento.businessObject;
  const [nome, setNome] = useState<string>(bo.name ?? "");
  useEffect(() => setNome(bo.name ?? ""), [bo.name]);
  const campos: Campo[] = todosCampos(processo).filter((c) => c.tipo !== "informativo" && c.tipo !== "consulta");
  const etapa = processo.etapas.find((e) => e.id === idEtapa(elemento.id));

  const salvarNome = () => {
    if ((bo.name ?? "") !== nome) servico("modeling").updateLabel(elemento, nome);
  };
  const mudarEtapa = (m: Partial<NonNullable<typeof etapa>>) =>
    void sincronizar({ etapas: processo.etapas.map((e) => (e.id === idEtapa(elemento.id) ? { ...e, ...m } : e)) });

  const campoNome = (rotulo: string) => (
    <Campo_ rotulo={rotulo}>
      <Input value={nome} onChange={(e) => setNome(e.target.value)} onBlur={salvarNome}
        onKeyDown={(e) => e.key === "Enter" && salvarNome()} />
    </Campo_>
  );

  const tipoTexto: Record<string, string> = {
    "bpmn:Participant": "Processo", "bpmn:Lane": "Função", "bpmn:StartEvent": "Início", "bpmn:EndEvent": "Fim",
    "bpmn:UserTask": "Atividade humana", "bpmn:Task": "Atividade humana", "bpmn:ServiceTask": "Automação",
    "bpmn:SendTask": "Atividade humana (envio)", "bpmn:ReceiveTask": "Atividade humana (recebimento)",
    "bpmn:ExclusiveGateway": "Decisão", "bpmn:SequenceFlow": "Seta", "bpmn:CallActivity": "Iniciar processo",
  };

  const cabecalho = (
    <div className="mb-4 flex items-center gap-2">
      <span className="rounded-md bg-secondary px-2 py-0.5 text-[11px] font-semibold text-secondary-foreground">
        {tipoTexto[elemento.type] ?? elemento.type.replace("bpmn:", "")}
      </span>
      {etapa && <code className="truncate text-[11px] text-muted-foreground">{etapa.id}</code>}
    </div>
  );

  // ---- função (raia do BPMN): quem faz ----
  if (elemento.type === "bpmn:Lane") {
    const raia = processo.raias.find((r) => r.id === elemento.id);
    const resp: Responsavel = raia?.responsavel ?? { descricao: bo.name ?? "Função" };
    const tipo = resp.tipo ?? (resp.funcao ? "funcao" : resp.procedure ? "procedure" : resp.grupo ? "grupo" : undefined);
    const funcao = tipo === "funcao" ? funcoes.find((f) => f.id === resp.funcao) : undefined;
    const valor = tipo === "funcao" && funcao ? `f:${resp.funcao}` : "";
    const nomePessoa = (login: string) => usuarios.find((u) => u.login === login)?.nome ?? login;
    const acesso = (login: string) => ACESSO[usuarios.find((u) => u.login === login)?.perfil ?? ""] ?? "";
    const escolher = (v: string) => {
      const f = funcoes.find((x) => `f:${x.id}` === v);
      if (f) aoEscolherFuncao(elemento.id, f);
    };
    return (
      <div className="flex flex-col gap-4">
        {cabecalho}
        <Campo_ rotulo="Quem faz as atividades">
          <Select value={valor} onValueChange={escolher}>
            <SelectTrigger><SelectValue placeholder="Escolha a função…" /></SelectTrigger>
            <SelectContent>
              {funcoes.map((f) => <SelectItem key={f.id} value={`f:${f.id}`}>{f.nome}</SelectItem>)}
            </SelectContent>
          </Select>
        </Campo_>
        {tipo === "funcao" && !funcao && (
          <p className="text-xs text-destructive">A função escolhida foi apagada. Escolha outra.</p>
        )}
        {funcao?.tem_subfuncao && (
          <Campo_ rotulo="Loja do pedido">
            <Select value={resp.campoLoja ?? ""}
              onValueChange={(v) => void sincronizar({
                raias: comResponsavel(processo, elemento.id, funcao.nome, { ...resp, campoLoja: v }),
              })}>
              <SelectTrigger><SelectValue placeholder="Campo com a loja…" /></SelectTrigger>
              <SelectContent>
                {campos.map((c) => <SelectItem key={c.id} value={c.id}>{c.rotulo}</SelectItem>)}
              </SelectContent>
            </Select>
            <p className="text-xs text-muted-foreground">
              As atividades vão só para quem desta função tem a loja do pedido.
            </p>
          </Campo_>
        )}
        {funcao && (
          <div className="flex flex-col gap-2 rounded-lg border border-border p-3">
            <div className="flex items-center justify-between">
              <span className="text-xs font-medium text-muted-foreground">
                {funcao.membros.length} pessoa{funcao.membros.length === 1 ? "" : "s"}
              </span>
              <button type="button" onClick={() => aoAbrirFuncao(funcao, null)}
                className="flex items-center gap-1 text-xs text-primary transition-opacity hover:opacity-80">
                <Pencil className="size-3" /> Editar pessoas
              </button>
            </div>
            {funcao.membros.length ? funcao.membros.map((m) => (
              <div key={m} className="flex items-center gap-2 text-sm">
                <Avatar nome={nomePessoa(m)} className="size-6 text-[10px]" />
                <span className="flex-1 truncate">{nomePessoa(m)}</span>
                <span className="text-[11px] text-muted-foreground">{acesso(m)}</span>
              </div>
            )) : <p className="text-xs text-destructive">Ninguém nesta função ainda.</p>}
          </div>
        )}
      </div>
    );
  }

  // ---- atividade humana ----
  if (ehHumano(elemento.type)) {
    const lanes = servico("elementRegistry").getAll().filter((e: Elemento) => e.type === "bpmn:Lane");
    const lane = raiaDoElemento(elemento, lanes);
    const tipo = (etapa?.tipo === "aprovacao" ? "aprovacao" : "tarefa") as "tarefa" | "aprovacao";
    return (
      <div className="flex flex-col gap-4">
        {cabecalho}
        {campoNome("Nome da atividade")}
        <Campo_ rotulo="Tipo">
          <Segmentado<"tarefa" | "aprovacao"> rotulo="Tipo da atividade" valor={tipo}
            aoMudar={(v) => { tiposNovos[elemento.id] = v; mudarEtapa({ tipo: v, prazoDiasUteis: v === "aprovacao" ? 2 : null }); }}
            opcoes={[{ valor: "tarefa", rotulo: "Tarefa" }, { valor: "aprovacao", rotulo: "Aprovação" }]} />
        </Campo_>
        {(
          <Campo_ rotulo={tipo === "aprovacao" ? "Prazo para aprovar" : "Prazo"}>
            <Segmentado<"dias" | "sem"> rotulo="Prazo" valor={etapa?.prazoDiasUteis == null ? "sem" : "dias"}
              aoMudar={(v) => mudarEtapa({ prazoDiasUteis: v === "sem" ? null : 2 })}
              opcoes={[{ valor: "dias", rotulo: "Em dias úteis" }, { valor: "sem", rotulo: "Sem limite" }]} />
            {etapa?.prazoDiasUteis == null ? (
              <p className="text-xs text-muted-foreground">
                {tipo === "aprovacao" ? "Fica com o responsável até ele aprovar ou reprovar." : "Fica com o responsável até ele concluir."}
              </p>
            ) : (
              <div className="flex items-center gap-2">
                <Input key={etapa.prazoDiasUteis} type="number" min={1} max={60} className="w-24" defaultValue={etapa.prazoDiasUteis}
                  onBlur={(e) => mudarEtapa({ prazoDiasUteis: Math.max(1, Number(e.target.value) || 1) })} />
                <span className="text-sm text-muted-foreground">dias úteis</span>
              </div>
            )}
          </Campo_>
        )}
        <div className="rounded-lg border border-border bg-muted/50 p-3 text-xs">
          <span className="text-muted-foreground">Quem faz: </span>
          {lane ? <strong>{lane.businessObject.name || "Função"}</strong> : <span className="text-destructive">coloque a atividade dentro de uma função</span>}
        </div>
        <SaidasDaAtividade elemento={elemento} servico={servico} aprovacao={tipo === "aprovacao"}
          comPrazo={etapa?.prazoDiasUteis != null} />
        <EditorAcessos modo="atividade" campos={campos} valor={etapa?.campos ?? {}}
          aoMudar={(c) => mudarEtapa({ campos: c })} />
      </div>
    );
  }

  // ---- início ----
  if (elemento.type === "bpmn:StartEvent") {
    const varios = processo.etapas.filter((e) => e.tipo === "inicio").length > 1;
    const lanes = servico("elementRegistry").getAll().filter((e: Elemento) => e.type === "bpmn:Lane");
    const lane = raiaDoElemento(elemento, lanes);
    return (
      <div className="flex flex-col gap-4">
        {cabecalho}
        {campoNome("Nome do início")}
        {varios && (
          <div className="rounded-lg border border-border bg-muted/50 p-3 text-xs">
            <span className="text-muted-foreground">Quem abre por aqui: </span>
            {lane ? <strong>{lane.businessObject.name || "Função"}</strong> : <span className="text-destructive">coloque o início dentro de uma função</span>}
            <p className="mt-1 text-muted-foreground">Com mais de um início, a pessoa escolhe por onde começa; cada um só para a sua função.</p>
          </div>
        )}
        <EditorAcessos modo="inicio" campos={campos} valor={etapa?.campos ?? {}}
          aoMudar={(c) => mudarEtapa({ campos: c })} />
      </div>
    );
  }

  // ---- iniciar outro processo ----
  if (elemento.type === "bpmn:CallActivity") {
    const ligados = Object.entries(etapa?.parametros ?? {});
    const origens = [
      { valor: "$protocolo", rotulo: "Sistema: protocolo" },
      { valor: "$solicitante", rotulo: "Sistema: quem pediu" },
      { valor: "$hoje", rotulo: "Sistema: data de hoje" },
      ...campos.map((c) => ({ valor: c.id, rotulo: c.rotulo })),
    ];
    const salvar = (lista: [string, string][]) => mudarEtapa({ parametros: Object.fromEntries(lista.filter(([k]) => k.trim())) });
    return (
      <div className="flex flex-col gap-4">
        {cabecalho}
        {campoNome("Nome da etapa")}
        <Campo_ rotulo="Processo que será aberto (código)">
          <Input key={etapa?.processoDestino ?? ""} defaultValue={etapa?.processoDestino ?? ""} placeholder="Ex.: RH.03"
            onBlur={(e) => mudarEtapa({ processoDestino: e.target.value.trim().toUpperCase() || null })} />
          <p className="text-xs text-muted-foreground">
            Abre um pedido desse processo em nome de quem pediu este e segue. Se ele ainda não estiver publicado, fica só no histórico.
          </p>
        </Campo_>
        <div className="flex flex-col gap-2">
          <Label className="text-xs text-muted-foreground">O que vai para o outro processo</Label>
          {ligados.map(([destino, origem], i) => (
            <div key={i} className="flex items-center gap-1.5">
              <Input className="h-8 min-w-0 flex-1 text-xs" defaultValue={destino} placeholder="campo de lá"
                onBlur={(e) => salvar(ligados.map((x, j) => (j === i ? [e.target.value.trim(), x[1]] : x)))} />
              <span className="text-muted-foreground">←</span>
              <select className="h-8 min-w-0 flex-1 rounded-md border border-border bg-card px-2 text-xs" value={origem}
                onChange={(e) => salvar(ligados.map((x, j) => (j === i ? [x[0], e.target.value] : x)))}>
                {origens.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
              </select>
              <button type="button" aria-label="Remover" onClick={() => salvar(ligados.filter((_, j) => j !== i))}
                className="flex size-7 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-destructive/10 hover:text-destructive">
                <X className="size-3.5" />
              </button>
            </div>
          ))}
          <button type="button" onClick={() => salvar([...ligados, [`campo_${ligados.length + 1}`, "$protocolo"]])}
            className="inline-flex h-8 items-center gap-1.5 self-start rounded-md border border-dashed border-border bg-card px-2.5 text-xs font-medium text-muted-foreground transition-all hover:border-primary/50 hover:bg-primary/5 hover:text-primary">
            <Plus className="size-3.5" /> Adicionar dado
          </button>
        </div>
      </div>
    );
  }

  // ---- automação ----
  if (elemento.type === "bpmn:ServiceTask" || elemento.type === "bpmn:ScriptTask") {
    const acoes = catalogo.filter((p) => p.tipo === "acao");
    const proc = catalogo.find((p) => p.nome === etapa?.procedure);
    const origens = [
      { valor: "$protocolo", rotulo: "Sistema: protocolo" },
      { valor: "$solicitante", rotulo: "Sistema: quem pediu" },
      ...campos.map((c) => ({ valor: c.id, rotulo: c.rotulo })),
    ];
    return (
      <div className="flex flex-col gap-4">
        {cabecalho}
        {campoNome("Nome da automação")}
        <Campo_ rotulo="Procedure executada">
          <Select value={etapa?.procedure ?? ""} onValueChange={(v) => {
            const p = catalogo.find((x) => x.nome === v);
            mudarEtapa({ procedure: v, parametros: p ? ligarParametros(p.parametros, campos) : {} });
          }}>
            <SelectTrigger><SelectValue placeholder="Escolha…" /></SelectTrigger>
            <SelectContent>
              {acoes.map((p) => <SelectItem key={p.nome} value={p.nome}>{p.nome}</SelectItem>)}
            </SelectContent>
          </Select>
        </Campo_>
        {proc && <p className="text-xs text-muted-foreground">{proc.descricao}</p>}
        {proc && (
          <LigacaoParametros parametros={proc.parametros} ligados={etapa?.parametros ?? {}} opcoes={origens}
            aoMudar={(l) => mudarEtapa({ parametros: l })} />
        )}
      </div>
    );
  }

  // ---- decisão ----
  if (elemento.type === "bpmn:ExclusiveGateway") {
    const cond = (etapa?.se && "campo" in etapa.se ? etapa.se : { campo: "", op: "=", valor: "" }) as {
      campo: string; op: string; valor?: unknown;
    };
    const campoCond = campos.find((c) => c.id === cond.campo);
    const saidas: Elemento[] = elemento.outgoing ?? [];
    return (
      <div className="flex flex-col gap-4">
        {cabecalho}
        {campoNome("Pergunta (ex.: Valor acima de 500?)")}
        <Campo_ rotulo="Se o campo">
          <Select value={cond.campo} onValueChange={(v) => mudarEtapa({ se: { ...cond, campo: v } })}>
            <SelectTrigger><SelectValue placeholder="Escolha o campo…" /></SelectTrigger>
            <SelectContent>{campos.map((c) => <SelectItem key={c.id} value={c.id}>{c.rotulo}</SelectItem>)}</SelectContent>
          </Select>
        </Campo_>
        <Campo_ rotulo="Operação">
          <Select value={cond.op} onValueChange={(v) => mudarEtapa({ se: { ...cond, op: v } })}>
            <SelectTrigger><SelectValue /></SelectTrigger>
            <SelectContent>{OPERADORES.map((o) => <SelectItem key={o.op} value={o.op}>{o.rotulo}</SelectItem>)}</SelectContent>
          </Select>
        </Campo_>
        {!["vazio", "preenchido"].includes(cond.op) && (
          <Campo_ rotulo="Valor">
            {campoCond?.opcoes.length ? (
              <Select value={String(cond.valor ?? "")} onValueChange={(v) => mudarEtapa({ se: { ...cond, valor: v } })}>
                <SelectTrigger><SelectValue placeholder="Escolha…" /></SelectTrigger>
                <SelectContent>{campoCond.opcoes.map((o) => <SelectItem key={o.valor} value={o.valor}>{o.rotulo}</SelectItem>)}</SelectContent>
              </Select>
            ) : (
              <Input defaultValue={String(cond.valor ?? "")} onBlur={(e) => {
                const bruto = e.target.value;
                mudarEtapa({ se: { ...cond, valor: bruto !== "" && !Number.isNaN(Number(bruto)) ? Number(bruto) : bruto } });
              }} />
            )}
          </Campo_>
        )}
        <div className="flex flex-col gap-2">
          <Label className="text-xs text-muted-foreground">Saídas</Label>
          {saidas.length === 0 && <p className="text-xs text-muted-foreground">Ligue duas setas saindo da decisão.</p>}
          {saidas.map((s) => (
            <div key={s.id} className="flex items-center justify-between gap-2 rounded-lg border border-border px-3 py-2 text-xs">
              <span className="truncate">→ {s.businessObject.targetRef?.name || "etapa"}</span>
              <Segmentado<string> rotulo="Resposta desta saída" valor={s.businessObject.name === "Não" ? "Não" : s.businessObject.name === "Sim" ? "Sim" : ""}
                aoMudar={(v) => servico("modeling").updateLabel(s, v)}
                opcoes={[{ valor: "Sim", rotulo: "Sim" }, { valor: "Não", rotulo: "Não" }]} />
            </div>
          ))}
        </div>
      </div>
    );
  }

  // ---- a Pool só segura as raias: nada para editar ----
  if (elemento.type === "bpmn:Participant") return cabecalho;

  // ---- seta, fim ----
  const rotulos: Record<string, string> = {
    "bpmn:SequenceFlow": "Rótulo da seta",
    "bpmn:EndEvent": "Nome do fim",
  };
  return (
    <div className={cn("flex flex-col gap-4")}>
      {cabecalho}
      {campoNome(rotulos[elemento.type] ?? "Nome")}
    </div>
  );
}

// ---------------- saídas de uma atividade: o caminho normal, "se reprovar" e "se o prazo vencer" ----------------

type Papel = "normal" | "reprovar" | "vencer";
const ROTULO_DO_PAPEL: Record<Papel, string> = { normal: "", reprovar: ROTULO_REPROVAR, vencer: ROTULO_VENCER };

function SaidasDaAtividade({ elemento, servico, aprovacao, comPrazo }: {
  elemento: Elemento;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  servico: (nome: string) => any;
  aprovacao: boolean;
  comPrazo: boolean;
}) {
  const saidas: Elemento[] = (elemento.outgoing ?? []).filter((s: Elemento) => s.type === "bpmn:SequenceFlow");
  const opcoes: { valor: Papel; rotulo: string }[] = [
    { valor: "normal", rotulo: "Segue" },
    ...(aprovacao ? [{ valor: "reprovar" as const, rotulo: "Reprovar" }] : []),
    ...(comPrazo ? [{ valor: "vencer" as const, rotulo: "Prazo vencido" }] : []),
  ];
  return (
    <div className="flex flex-col gap-2">
      <Label className="text-xs text-muted-foreground">Saídas</Label>
      {saidas.length === 0 && <p className="text-xs text-muted-foreground">Ligue uma seta até a próxima etapa.</p>}
      {saidas.map((s) => (
        <div key={s.id} className="flex flex-col gap-1.5 rounded-lg border border-border px-3 py-2 text-xs">
          <span className="truncate">→ {s.businessObject.targetRef?.name || "etapa"}</span>
          {opcoes.length > 1 && (
            <Segmentado<Papel> rotulo="Quando seguir por esta seta" valor={papelDaSeta(s.businessObject.name)}
              aoMudar={(v) => servico("modeling").updateLabel(s, ROTULO_DO_PAPEL[v])} opcoes={opcoes} />
          )}
        </div>
      ))}
      {(aprovacao || comPrazo) && (
        <p className="text-xs text-muted-foreground">
          {aprovacao && "Sem seta de reprovar, reprovar encerra o pedido. "}
          {comPrazo && "Com seta de prazo vencido, a tarefa sai de quem estava e o pedido segue por ela."}
        </p>
      )}
    </div>
  );
}

// ---------------- campos por etapa ----------------

const ACESSOS_ATIVIDADE: { valor: AcessoCampo | ""; rotulo: string }[] = [
  { valor: "", rotulo: "Só ver" },
  { valor: "editavel", rotulo: "Preencher" },
  { valor: "obrigatorio", rotulo: "Obrigatório" },
];
const ACESSOS_INICIO: { valor: AcessoCampo | ""; rotulo: string }[] = [
  { valor: "", rotulo: "Como no formulário" },
  { valor: "oculto", rotulo: "Esconder" },
  { valor: "leitura", rotulo: "Só ver" },
  { valor: "editavel", rotulo: "Preencher" },
  { valor: "obrigatorio", rotulo: "Obrigatório" },
];

/** O que a etapa faz com cada campo do formulário. Na atividade, a pessoa preenche só os marcados. */
function EditorAcessos({ modo, campos, valor, aoMudar }: {
  modo: "inicio" | "atividade";
  campos: Campo[];
  valor: Record<string, AcessoCampo>;
  aoMudar: (v: Record<string, AcessoCampo>) => void;
}) {
  const [aberto, setAberto] = useState(Object.keys(valor).length > 0);
  const [busca, setBusca] = useState("");
  const opcoes = modo === "inicio" ? ACESSOS_INICIO : ACESSOS_ATIVIDADE;
  const marcados = Object.keys(valor).length;
  const mudar = (id: string, a: AcessoCampo | "") => {
    const { [id]: _antes, ...resto } = valor;
    aoMudar(a ? { ...resto, [id]: a } : resto);
  };
  const lista = campos.filter((c) => !busca || c.rotulo.toLowerCase().includes(busca.toLowerCase()));
  return (
    <div className="flex flex-col gap-2">
      <button type="button" onClick={() => setAberto((x) => !x)}
        className="flex items-center justify-between text-left text-xs font-medium text-muted-foreground hover:text-foreground">
        {modo === "inicio" ? "Campos neste início" : "Campos desta etapa"}
        <span className="rounded-md bg-secondary px-1.5 py-0.5 text-[11px]">
          {marcados ? `${marcados} ajustado${marcados === 1 ? "" : "s"}` : aberto ? "fechar" : "abrir"}
        </span>
      </button>
      {aberto && (
        <>
          <p className="text-xs text-muted-foreground">
            {modo === "inicio"
              ? "O que alguma atividade preenche fica escondido na abertura, a não ser que você escolha outra coisa aqui."
              : "A pessoa preenche os marcados ao concluir; o resto do pedido ela só vê."}
          </p>
          {campos.length > 8 && (
            <Input className="h-8 text-xs" placeholder="Procurar campo…" value={busca} onChange={(e) => setBusca(e.target.value)} />
          )}
          <div className="flex max-h-72 flex-col gap-1 overflow-y-auto">
            {lista.map((c) => (
              <label key={c.id} className={cn("flex items-center gap-2 rounded-md px-2 py-1 text-xs hover:bg-muted/60",
                valor[c.id] && "bg-primary/5")}>
                <span className="min-w-0 flex-1 truncate" title={c.rotulo}>{c.rotulo}</span>
                <select className="h-7 shrink-0 rounded-md border border-border bg-card px-1.5 text-xs" value={valor[c.id] ?? ""}
                  aria-label={`O que fazer com ${c.rotulo}`} onChange={(e) => mudar(c.id, e.target.value as AcessoCampo | "")}>
                  {opcoes.map((o) => <option key={o.valor} value={o.valor}>{o.rotulo}</option>)}
                </select>
              </label>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

function dentroDe(el: Elemento, pai: Elemento): boolean {
  for (let x = el.parent; x; x = x.parent) if (x === pai) return true;
  return false;
}
