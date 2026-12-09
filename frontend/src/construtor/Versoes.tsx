/* Versões publicadas de um processo: ver o desenho de qualquer uma e restaurar como rascunho. */
import NavigatedViewer from "bpmn-js/lib/NavigatedViewer";
import { motion } from "motion/react";
import { FileText, History, RotateCcw, Trash2, Workflow } from "lucide-react";
import EditorFormulario from "./EditorFormulario";
import { Segmentado } from "@/components/ui/escolhas";
import { useEffect, useRef, useState } from "react";
import { api, type Processo, type VersaoProcesso } from "@/api";
import { toast } from "@/components/ui/avisos";
import { Badge, Card, Skeleton } from "@/components/ui/basicos";
import { Button } from "@/components/ui/button";
import { Confirmacao } from "@/components/Confirmacao";
import { cn } from "@/lib/utils";

const formatoData = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" });

function Desenho({ xml }: { xml: string }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const v = new NavigatedViewer({ container: ref.current! });
    v.importXML(xml)
      .then(() => (v.get("canvas") as { zoom: (z: string, c: string) => void }).zoom("fit-viewport", "auto"))
      .catch(() => undefined);
    return () => v.destroy();
  }, [xml]);
  return <div ref={ref} className="modelador-bpmn h-[460px] w-full" />;
}

export default function Versoes({ codigo, temAlteracoes, aoRestaurar, aoApagar, podeRestaurar = true }: {
  codigo: string;
  temAlteracoes: boolean;
  /** Em produção não se restaura (o rascunho só vem pelo Importar). */
  podeRestaurar?: boolean;
  aoRestaurar: () => void;
  /** Depois de apagar: a versão no ar e o número do rascunho podem ter mudado. */
  aoApagar: () => void;
}) {
  const [versoes, setVersoes] = useState<VersaoProcesso[] | null>(null);
  const [ver, setVer] = useState<"fluxo" | "formulario">("fluxo");
  const [escolhida, setEscolhida] = useState<number | null>(null);
  const [processo, setProcesso] = useState<Processo | null>(null);
  const [confirmar, setConfirmar] = useState(false);
  const [confirmarApagar, setConfirmarApagar] = useState(false);
  const [ocupado, setOcupado] = useState(false);

  const carregar = () =>
    api.versoes(codigo)
      .then((v) => {
        setVersoes(v);
        setEscolhida(v[0]?.versao ?? null);
      })
      .catch((e: Error) => toast.error(e.message));
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => void carregar(), [codigo]);

  const apagar = async () => {
    if (escolhida === null) return;
    setOcupado(true);
    try {
      await api.apagarVersao(codigo, escolhida);
      toast.success(`Versão ${escolhida} apagada.`);
      setConfirmarApagar(false);
      await carregar();
      aoApagar();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  useEffect(() => {
    if (escolhida === null) return;
    setProcesso(null);
    api.versao(codigo, escolhida).then(setProcesso).catch((e: Error) => toast.error(e.message));
  }, [codigo, escolhida]);

  const restaurar = async () => {
    if (escolhida === null) return;
    setOcupado(true);
    try {
      await api.restaurarVersao(codigo, escolhida);
      toast.success(`A versão ${escolhida} virou o rascunho. Publique para colocá-la no ar.`);
      setConfirmar(false);
      aoRestaurar();
    } catch (e) {
      toast.error((e as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  if (versoes === null) return <Skeleton className="h-96 w-full rounded-xl" />;
  if (!versoes.length) {
    return (
      <Card className="items-center py-14 text-center text-sm text-muted-foreground">
        <History className="size-8 text-muted-foreground/60" />
        Este processo ainda não foi publicado.
      </Card>
    );
  }

  const atual = versoes.find((v) => v.versao === escolhida);
  const nome = (n: number | null | undefined) => versoes.find((v) => v.versao === n)?.rotulo ?? String(n ?? "");
  const humanas = processo?.etapas.filter((e) => e.tipo === "aprovacao" || e.tipo === "tarefa").length ?? 0;
  const campos = processo?.formulario.passos.flatMap((p) => p.secoes.flatMap((s) => s.campos)).length ?? 0;

  return (
    <div className="grid gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
      <Card className="gap-1 p-2">
        {versoes.map((v, i) => (
          <motion.button
            key={v.versao}
            type="button"
            initial={{ opacity: 0, x: -6 }}
            animate={{ opacity: 1, x: 0, transition: { delay: i * 0.03 } }}
            onClick={() => setEscolhida(v.versao)}
            className={cn(
              "flex flex-col gap-1 rounded-lg px-3 py-2.5 text-left transition-all hover:bg-muted",
              v.versao === escolhida && "bg-primary/8 ring-1 ring-primary/30 hover:bg-primary/10",
            )}
          >
            <span className="flex items-center gap-2 text-sm font-semibold">
              Versão {v.rotulo}
              {v.atual && <Badge variant="forte">no ar</Badge>}
            </span>
            <span className="text-xs text-muted-foreground">
              {v.publicada_em ? `${formatoData.format(new Date(v.publicada_em))} · ${v.publicada_por}` : "Versão inicial"}
            </span>
            <span className="text-xs text-muted-foreground">
              {v.pedidos} pedido{v.pedidos === 1 ? "" : "s"}
              {v.pedidos_em_andamento > 0 && ` · ${v.pedidos_em_andamento} em andamento`}
            </span>
          </motion.button>
        ))}
      </Card>

      <Card className="gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-xl font-semibold">Versão {nome(escolhida)}{processo ? ` · ${processo.nome}` : ""}</h2>
            {processo && (
              <p className="text-sm text-muted-foreground">
                {processo.etapas.length} etapas ({humanas} com pessoas) · {campos} campos no formulário
              </p>
            )}
          </div>
          <div className="flex flex-wrap items-center justify-end gap-2">
            {podeRestaurar && atual && !atual.atual && (
              <Button variant="outline" onClick={() => setConfirmar(true)}>
                <RotateCcw /> Restaurar esta versão
              </Button>
            )}
            {atual && (atual.pedidos === 0 && versoes.length > 1 ? (
              <Button variant="outline" onClick={() => setConfirmarApagar(true)}
                className="border-destructive/30 text-destructive hover:border-destructive/50 hover:bg-destructive/5 hover:text-destructive">
                <Trash2 /> Apagar esta versão
              </Button>
            ) : (
              <span className="text-xs text-muted-foreground">
                {atual.pedidos > 0 ? "Tem pedidos: não pode ser apagada." : "Única versão: não pode ser apagada."}
              </span>
            ))}
          </div>
        </div>
        <div>
          <Segmentado<"fluxo" | "formulario"> rotulo="O que ver" valor={ver} aoMudar={setVer}
            opcoes={[
              { valor: "fluxo", rotulo: <span className="inline-flex items-center gap-1.5"><Workflow className="size-4" /> Fluxo</span> },
              { valor: "formulario", rotulo: <span className="inline-flex items-center gap-1.5"><FileText className="size-4" /> Formulário</span> },
            ]} />
        </div>
        {ver === "fluxo" ? (
          <div className="overflow-hidden rounded-lg border border-border bg-[radial-gradient(circle,#e4e4e7_1px,transparent_1px)] [background-size:18px_18px]">
            {processo?.bpmn ? <Desenho xml={processo.bpmn} /> : <Skeleton className="h-[460px] w-full" />}
          </div>
        ) : processo ? (
          <EditorFormulario key={`${codigo}-${escolhida}`} processo={processo} catalogo={[]} idsComProblema={new Set()}
            aoMudar={() => undefined} somenteVer />
        ) : <Skeleton className="h-[460px] w-full" />}
      </Card>

      <Confirmacao
        aberto={confirmar}
        titulo={`Restaurar a versão ${nome(escolhida)}?`}
        texto={`O rascunho passa a ser igual à versão ${nome(escolhida)}${temAlteracoes ? " e as alterações não publicadas se perdem" : ""}. A versão no ar só muda quando você publicar.`}
        botao="Restaurar"
        ocupado={ocupado}
        aoConfirmar={restaurar}
        aoFechar={() => setConfirmar(false)}
      />
      <Confirmacao
        aberto={confirmarApagar}
        titulo={`Apagar a versão ${nome(escolhida)}?`}
        texto={atual?.atual
          ? `A versão ${nome(escolhida)} sai do ar e a versão ${versoes.find((v) => !v.atual)?.rotulo} volta a valer para os pedidos novos. Não dá para desfazer.`
          : `A versão ${nome(escolhida)} some da lista de versões. Não dá para desfazer.`}
        botao="Apagar versão"
        ocupado={ocupado}
        aoConfirmar={apagar}
        aoFechar={() => setConfirmarApagar(false)}
      />
    </div>
  );
}
