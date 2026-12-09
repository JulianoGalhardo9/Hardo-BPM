/* Faixa no topo que diz em que ambiente a pessoa está (some em produção).
   Em desenvolvimento, o admin troca o modo (Desenvolvimento ou Produção) na engrenagem do menu
   ou no botão da faixa: o modo Produção só esconde a faixa, para mostrar o sistema como ficará. */
import { FlaskConical, MonitorCheck, Wrench } from "lucide-react";
import { useEffect, useState } from "react";
import { api, type Ambiente } from "@/api";
import { toast } from "@/components/ui/avisos";
import { cn } from "@/lib/utils";

/** Altura da faixa: o menu lateral e o topo do celular ficam logo abaixo dela. */
export const ALTURA_FAIXA = 28;

type Estado = { ambiente: Ambiente; podeTrocar: boolean };

let atual: Estado | null = null;
let lendo: Promise<void> | null = null;
const ouvintes = new Set<(e: Estado) => void>();

function ler(): Promise<void> {
  lendo = api.configLogin()
    .then((c) => ({ ambiente: c.ambiente ?? "prod", podeTrocar: Boolean(c.pode_trocar_modo) }))
    .catch(() => ({ ambiente: "prod" as const, podeTrocar: false }))
    .then((e) => {
      atual = e;
      ouvintes.forEach((f) => f(e));
    });
  return lendo;
}

/** Ambiente como a tela deve mostrar e se o modo pode ser trocado (só em desenvolvimento). */
export function useAmbiente(): Estado | null {
  const [estado, setEstado] = useState<Estado | null>(atual);
  useEffect(() => {
    ouvintes.add(setEstado);
    if (!lendo) ler();
    else if (atual) setEstado(atual);
    return () => { ouvintes.delete(setEstado); };
  }, []);
  return estado;
}

/** Liga ou desliga o modo produção (só admin, só em desenvolvimento). Vale para todos. */
export async function trocarModo(modo: "dev" | "prod") {
  try {
    await api.trocarModo(modo);
    await ler();
    toast.success(modo === "prod" ? "Modo produção ligado." : "Modo homologação ligado.");
  } catch (e) {
    toast.error(e instanceof Error ? e.message : "Não deu para trocar o modo.");
  }
}

const FAIXAS = {
  hml: {
    icone: FlaskConical,
    titulo: "Homologação",
    texto: "Ambiente de teste: os pedidos daqui não valem e o banco é uma cópia.",
    classe: "bg-amber-400 text-amber-950",
    sigla: "HML",
  },
  dev: {
    icone: Wrench,
    titulo: "Desenvolvimento",
    texto: "",
    classe: "bg-zinc-800 text-zinc-100",
    sigla: "DEV",
  },
} as const;

/** `trocavel`: mostra o botão "Ver como produção" (o admin, já dentro do sistema). */
export function FaixaAmbiente({ trocavel = false }: { trocavel?: boolean }) {
  const estado = useAmbiente();
  const ambiente = estado?.ambiente ?? null;
  const faixa = ambiente && ambiente !== "prod" ? FAIXAS[ambiente] : null;

  useEffect(() => {
    // a altura vira variável de CSS, para o que é "grudado" no topo descer junto
    document.documentElement.style.setProperty("--faixa", faixa ? `${ALTURA_FAIXA}px` : "0px");
    const base = document.title.replace(/^\[(HML|DEV)\] /, "");
    // em desenvolvimento o título fica limpo; só a homologação ganha [HML]
    document.title = faixa && faixa.sigla !== "DEV" ? `[${faixa.sigla}] ${base}` : base;
  }, [faixa]);

  if (!faixa) return null;
  const Icone = faixa.icone;
  return (
    <div role="status" aria-label={`Ambiente: ${faixa.titulo}`}
      style={{ height: ALTURA_FAIXA }}
      className={cn("sticky top-0 z-50 flex w-full items-center justify-center gap-2 px-4 text-xs", faixa.classe)}>
      <Icone className="size-3.5 shrink-0" />
      <span className="font-semibold uppercase tracking-wider">{faixa.titulo}</span>
      {faixa.texto && <span className="hidden truncate opacity-80 sm:inline">· {faixa.texto}</span>}
      {trocavel && estado?.podeTrocar && (
        <button type="button" onClick={() => trocarModo("prod")}
          className="absolute right-3 inline-flex items-center gap-1.5 rounded-md px-2 py-0.5 font-medium opacity-80 ring-1 ring-white/25 transition hover:bg-white/10 hover:opacity-100">
          <MonitorCheck className="size-3.5" /> Ver como produção
        </button>
      )}
    </div>
  );
}
