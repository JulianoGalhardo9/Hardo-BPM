/* Desenho BPMN do processo com o caminho do pedido pintado: feito, etapa atual, erro e o que falta.
   Só para ver: abre com o fluxo inteiro na tela; os botões dão zoom, arrastar o fundo move e
   "Ampliar" deixa o desenho maior. Não se edita nada. */
import Viewer from "bpmn-js/lib/NavigatedViewer";
import "bpmn-js/dist/assets/diagram-js.css";
import "bpmn-js/dist/assets/bpmn-js.css";
import "bpmn-js/dist/assets/bpmn-font/css/bpmn-embedded.css";
import { Maximize2, Minimize2, Minus, Plus, Scan } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { idEtapa } from "@/construtor/bpmnParaDefinicao";
import { cn } from "@/lib/utils";

type Elemento = {
  id: string;
  type: string;
  source?: Elemento;
  target?: Elemento;
  outgoing?: Elemento[];
};

const ALCANCADO = new Set(["feito", "atual", "erro"]);

const LEGENDA = [
  { rotulo: "Feito", cor: "bg-emerald-100 ring-emerald-500" },
  { rotulo: "Está aqui", cor: "bg-indigo-100 ring-indigo-600" },
  { rotulo: "Erro", cor: "bg-red-100 ring-red-500" },
  { rotulo: "A seguir", cor: "bg-white ring-zinc-300" },
  { rotulo: "Não executada", cor: "bg-zinc-100 ring-zinc-300" },
];

export default function FluxoPedido({ xml, estados, caminho, className }: {
  xml: string;
  estados: Record<string, string>;
  /** Setas que o pedido percorreu (etapa de → etapa para). Sem ele, deduz pelas etapas alcançadas. */
  caminho?: [string, string][] | null;
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<{ zoom: (z?: string | number, c?: string | { x: number; y: number }) => number } | null>(null);
  const [zoom, setZoom] = useState(1);
  const [ampliado, setAmpliado] = useState(false);

  const caber = () => {
    const c = canvasRef.current;
    if (c) setZoom(c.zoom("fit-viewport", "auto"));
  };
  const mudarZoom = (fator: number) => {
    const c = canvasRef.current;
    if (!c) return;
    const box = ref.current!.getBoundingClientRect();
    const novo = Math.min(4, Math.max(0.2, c.zoom() * fator));
    setZoom(c.zoom(novo, { x: box.width / 2, y: box.height / 2 }));
  };

  useEffect(() => {
    // sem a rodinha do mouse: ela continua rolando a página
    const v = new Viewer({ container: ref.current!, zoomScroll: { enabled: false } } as ConstructorParameters<typeof Viewer>[0]);
    canvasRef.current = v.get("canvas");
    const observador = new ResizeObserver(() => caber());
    v.importXML(xml)
      .then(() => {
        const canvas = v.get("canvas") as {
          zoom: (z: string | number, c?: string) => number;
          addMarker: (id: string, m: string) => void;
        };
        const registro = v.get("elementRegistry") as { getAll: () => Elemento[] };
        const todos = registro.getAll();
        const estado = new Map<string, string>();
        for (const el of todos) {
          const e = estados[idEtapa(el.id)];
          if (e) estado.set(el.id, e);
        }
        // decisões (gateways) contam como feitas quando o pedido seguiu por uma das saídas
        const percorridas = caminho ? new Set(caminho.map(([de, para]) => `${de}>${para}`)) : null;
        let mudou = !percorridas;
        while (mudou) {
          mudou = false;
          for (const el of todos) {
            if (!el.type.endsWith("Gateway") || ALCANCADO.has(estado.get(el.id) ?? "")) continue;
            if ((el.outgoing ?? []).some((s) => s.target && ALCANCADO.has(estado.get(s.target.id) ?? ""))) {
              estado.set(el.id, "feito");
              mudou = true;
            }
          }
        }
        for (const [id, e] of estado) canvas.addMarker(id, `etapa-${e}`);
        // setas por onde o pedido passou
        for (const el of todos) {
          if (el.type !== "bpmn:SequenceFlow" || !el.source || !el.target) continue;
          const passou = percorridas
            ? percorridas.has(`${idEtapa(el.source.id)}>${idEtapa(el.target.id)}`)
            : ALCANCADO.has(estado.get(el.source.id) ?? "") && ALCANCADO.has(estado.get(el.target.id) ?? "");
          if (passou) {
            canvas.addMarker(el.id, "seta-percorrida");
          }
        }
        caber();
        observador.observe(ref.current!);
      })
      .catch(() => undefined);
    return () => {
      observador.disconnect();
      canvasRef.current = null;
      v.destroy();
    };
  }, [xml, estados, caminho]);

  return (
    <div className={cn("flex flex-col gap-3", className)}>
      <div className="relative overflow-hidden rounded-lg border border-border bg-white">
        <div ref={ref} className={cn("modelador-bpmn fluxo-pedido w-full cursor-grab transition-[height] duration-300 active:cursor-grabbing",
          ampliado ? "h-[75vh]" : "h-[420px]")} />
        <div className="absolute top-2 right-2 flex items-center gap-0.5 rounded-lg border border-border bg-card/95 p-0.5 shadow-sm backdrop-blur">
          <BotaoZoom titulo="Diminuir" onClick={() => mudarZoom(1 / 1.25)}><Minus /></BotaoZoom>
          <span className="w-11 text-center text-xs tabular-nums text-muted-foreground">{Math.round(zoom * 100)}%</span>
          <BotaoZoom titulo="Aumentar" onClick={() => mudarZoom(1.25)}><Plus /></BotaoZoom>
          <span className="mx-0.5 h-5 w-px bg-border" />
          <BotaoZoom titulo="Ver o fluxo inteiro" onClick={caber}><Scan /></BotaoZoom>
          <BotaoZoom titulo={ampliado ? "Diminuir a área" : "Ampliar a área"} onClick={() => setAmpliado((a) => !a)}>
            {ampliado ? <Minimize2 /> : <Maximize2 />}
          </BotaoZoom>
        </div>
        <span className="pointer-events-none absolute bottom-2 left-3 text-[11px] text-muted-foreground">Arraste para mover</span>
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {LEGENDA.map((l) => (
          <li key={l.rotulo} className="inline-flex items-center gap-1.5">
            <span className={cn("size-3 rounded-sm ring-2", l.cor)} aria-hidden="true" />
            {l.rotulo}
          </li>
        ))}
      </ul>
    </div>
  );
}

function BotaoZoom({ titulo, onClick, children }: { titulo: string; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" title={titulo} aria-label={titulo} onClick={onClick}
      className="flex size-7 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-muted hover:text-foreground [&_svg]:size-4">
      {children}
    </button>
  );
}
